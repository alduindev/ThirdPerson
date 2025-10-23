import os, importlib.util, tempfile, shutil, struct, requests
from setuptools import setup
from pybind11.setup_helpers import Pybind11Extension, build_ext
from direct.showbase.ShowBase import ShowBase
from panda3d.core import (
    DirectionalLight, AmbientLight, Vec3, Vec4,
    Texture, TextureStage, CardMaker, Filename, WindowProperties
)
from panda3d.core import (
    CollisionTraverser, CollisionNode, CollisionBox, CollideMask
)
from direct.task import Task
from math import sin, cos, radians
from player_animations import PlayerController

MODULE_NAME = "engine_cpp"
MODULE_FILE = f"{MODULE_NAME}.pyd" if os.name == "nt" else f"{MODULE_NAME}.so"

def build_cpp():
    cpp_code = r"""
    #include <pybind11/pybind11.h>
    #include <cmath>
    #include <cstring>
    namespace py = pybind11;

    struct State { float x; float y; float z; float yaw; float velY; bool grounded; };

    class Engine {
    public:
        State s;
        float walkSpeed = 8.0f;
        float runSpeed = 14.0f;
        float gravity = 25.0f;
        float jumpForce = 10.0f;

        Engine(){ s = {0, 0, 0, 0, 0, true}; }

        py::bytes move(bool w,bool sKey,bool a,bool d,bool run,bool jump,float dt,float camYawDeg){
            const float PI = 3.1415926535f;
            float rad = camYawDeg * PI/180.0f;

            float fx = std::sin(rad), fz = std::cos(rad);
            float rx = std::sin(rad + PI*0.5f), rz = std::cos(rad + PI*0.5f);

            float dx = 0.0f, dz = 0.0f;
            if (w)   { dx += fx; dz += fz; }
            if (sKey){ dx -= fx; dz -= fz; }
            if (a)   { dx -= rx; dz -= rz; }
            if (d)   { dx += rx; dz += rz; }

            float len = std::sqrt(dx*dx + dz*dz);
            if (len > 1e-6f) {
                dx /= len; dz /= len;
                float speed = run ? runSpeed : walkSpeed;
                s.x += dx * speed * dt;
                s.z += dz * speed * dt;
                float ang = std::atan2(-dx, -dz) * 180.0f/PI;
                s.yaw = ang;
            }

            if (!s.grounded) {
                s.velY -= gravity * dt;
                s.y += s.velY * dt;
                if (s.y <= 0) { s.y = 0; s.velY = 0; s.grounded = true; }
            }
            else if (jump) {
                s.grounded = false;
                s.velY = jumpForce;
            }

            char buf[sizeof(State)];
            std::memcpy(buf, &s, sizeof(State));
            return py::bytes(buf, sizeof(State));
        }
    };

    PYBIND11_MODULE(engine_cpp, m){
        py::class_<Engine>(m, "Engine")
            .def(py::init<>())
            .def("move", &Engine::move)
            .def_readwrite("walkSpeed", &Engine::walkSpeed)
            .def_readwrite("runSpeed", &Engine::runSpeed)
            .def_readwrite("gravity", &Engine::gravity)
            .def_readwrite("jumpForce", &Engine::jumpForce);
    }
    """

    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "engine_cpp.cpp")
    with open(src, "w") as f: f.write(cpp_code)
    ext = [Pybind11Extension("engine_cpp", [src])]
    setup(
        name="engine_cpp",
        ext_modules=ext,
        cmdclass={"build_ext": build_ext},
        script_args=["build_ext", "--inplace"],
        options={"build_ext": {"build_lib": tmp}},
    )
    for f in os.listdir(tmp):
        if f.startswith("engine_cpp") and f.endswith((".pyd", ".so")):
            os.replace(os.path.join(tmp, f), MODULE_FILE)
            break
    shutil.rmtree(tmp, ignore_errors=True)

def load_engine():
    if not os.path.exists(MODULE_FILE):
        build_cpp()
    spec = importlib.util.spec_from_file_location(MODULE_NAME, MODULE_FILE)
    engine_cpp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine_cpp)
    return engine_cpp.Engine()


class ThirdPersonGame(ShowBase):
    def __init__(self, engine):
        super().__init__()
        self.disableMouse()
        self.engine = engine

        self.cTrav = CollisionTraverser("mainTraverser")

        self.player = PlayerController(self)
        self.taskMgr.doMethodLater(0.1, self.lock_mouse, "lock_mouse")

        cm = CardMaker("ground")
        cm.setFrame(-100, 100, -100, 100)
        ground = self.render.attachNewNode(cm.generate())
        ground.setP(-90)
        ground.setPos(0, 0, 0)

        try:
            texture_url = "https://i.pinimg.com/736x/6f/7c/c4/6f7cc449361f10de0fbc73d91e22aab1.jpg"
            tmp_file = os.path.join(tempfile.gettempdir(), "terrain_texture.jpg")
            r = requests.get(texture_url, timeout=10)
            r.raise_for_status()
            with open(tmp_file, "wb") as f: f.write(r.content)
            tex = self.loader.loadTexture(Filename.fromOsSpecific(tmp_file))
            ground.setTexture(tex)
            ground.setTexScale(TextureStage.getDefault(), 50, 50)
        except: 
            pass

        ground_col = CollisionNode("ground_col")
        ground_col.addSolid(CollisionBox(Vec3(0,0,0), 100, 100, 1))
        ground_col.setIntoCollideMask(CollideMask.bit(0))
        self.render.attachNewNode(ground_col)

        dlight = DirectionalLight('dlight')
        dlight.setColor(Vec4(1, 1, 1, 1))
        dlnp = self.render.attachNewNode(dlight)
        dlnp.setHpr(45, -60, 0)
        self.render.setLight(dlnp)

        alight = AmbientLight('alight')
        alight.setColor(Vec4(0.4, 0.4, 0.4, 1))
        alnp = self.render.attachNewNode(alight)
        self.render.setLight(alnp)

        self.actor = self.player.load_or_fallback_actor()
        self.actor.reparentTo(self.render)
        self.actor.setPos(0, 0, 0)

        self.camera_distance = 12
        self.camera_height = 3
        self.camera_yaw = 0
        self.camera_pitch = 10

        self.keyMap = {k: False for k in ["w","s","a","d","shift","space"]}
        for k in ["w","s","a","d"]:
            self.accept(k, self.updateKeyMap, [k, True])
            self.accept(k+"-up", self.updateKeyMap, [k, False])
        self.accept("shift", self.updateKeyMap, ["shift", True])
        self.accept("shift-up", self.updateKeyMap, ["shift", False])
        self.accept("space", self.updateKeyMap, ["space", True])
        self.accept("space-up", self.updateKeyMap, ["space", False])

        props = self.win.getProperties()
        self.center_x = props.getXSize() // 2
        self.center_y = props.getYSize() // 2
        self.mouse_active = True

        self.create_castle()

        self.taskMgr.add(self.update, "update")

    def create_castle(self):
        def make_block(name, x, y, z, sx, sy, sz, color=(0.5, 0.45, 0.4, 1), collidable=True):

            cm = CardMaker(name)
            cm.setFrame(-1, 1, -1, 1)
            node = self.render.attachNewNode(cm.generate())
            node.setP(-90)
            node.setPos(x, y, z)
            node.setScale(sx, sy, sz)
            node.setColor(*color)

            if collidable:
                cnode = CollisionNode(f"{name}_col")
                
                cbox = CollisionBox(Vec3(x, y, z), sx, sy, sz)
                cnode.addSolid(cbox)
                cnode.setIntoCollideMask(CollideMask.bit(0))
                self.render.attachNewNode(cnode)

            return node

        cell = 5
        ring = 3  
        wall_sz = (2, 2, 3) 
        wall_z = 2
        
        gate_half_width = 2
        def is_gate_open(i, j):
            
            if j == -ring and -gate_half_width <= i <= gate_half_width:
                return True
            
            if j == ring and -gate_half_width <= i <= gate_half_width:
                return True
            return False

        for i in range(-ring, ring + 1):
            for j in range(-ring, ring + 1):
                if abs(i) == ring or abs(j) == ring:
                    if is_gate_open(i, j):
                        
                        continue
                    x = i * cell
                    y = j * cell
                    make_block("wall", x, y, wall_z, *wall_sz)

        tower_color = (0.45, 0.4, 0.35, 1)
        tower_scale = (3, 3, 8)
        for (ix, jy) in [(-ring, -ring), (ring, -ring), (-ring, ring), (ring, ring)]:
            x = ix * cell
            y = jy * cell
            make_block("tower", x, y, 6, *tower_scale, color=tower_color)

        for dx in [- (gate_half_width + 1) * cell, (gate_half_width + 1) * cell]:
            make_block("gate_pillar_s", dx, -ring * cell, 2, 1.2, 0.8, 3, color=(0.35, 0.3, 0.25, 1))
            
        for dx in [- (gate_half_width + 1) * cell, (gate_half_width + 1) * cell]:
            make_block("gate_pillar_n", dx, ring * cell, 2, 1.2, 0.8, 3, color=(0.35, 0.3, 0.25, 1))

        steps = 10
        step_height = 0.6
        step_depth = 1.5
        start_x = ring * cell - 1.0
        start_y = (ring - 1) * cell
        for k in range(steps):
            x = start_x - 0.0
            y = start_y - k * (step_depth * 2.0)
            z = 0.5 + k * step_height
            make_block("stair", x, y, z, 1.8, step_depth, 0.3, color=(0.42, 0.38, 0.34, 1))


    def lock_mouse(self, task):
        props = WindowProperties()
        props.setCursorHidden(True)
        props.setMouseMode(WindowProperties.M_relative)
        self.win.requestProperties(props)
        self.center_x = self.win.getXSize() // 2
        self.center_y = self.win.getYSize() // 2
        self.win.movePointer(0, self.center_x, self.center_y)
        return task.done

    def updateKeyMap(self, key, value):
        self.keyMap[key] = value

    def update(self, task):
        dt = globalClock.getDt()
        if self.mouse_active and self.mouseWatcherNode.hasMouse():
            md = self.win.getPointer(0)
            delta_x = (md.getX() - self.center_x) * 0.2
            delta_y = (md.getY() - self.center_y) * 0.2
            self.camera_yaw += delta_x
            self.camera_pitch += delta_y
            self.camera_pitch = max(-45, min(60, self.camera_pitch))
            self.win.movePointer(0, self.center_x, self.center_y)

        raw = self.engine.move(
            self.keyMap["w"], self.keyMap["s"],
            self.keyMap["a"], self.keyMap["d"],
            self.keyMap["shift"], self.keyMap["space"],
            dt, self.camera_yaw
        )
        x, y, z, yaw_deg, velY, grounded = struct.unpack('5f ?', raw[:struct.calcsize("5f ?")])
        self.actor.setPos(x, z, y)
        self.actor.setH(-yaw_deg)
        moving = self.keyMap["w"] or self.keyMap["a"] or self.keyMap["s"] or self.keyMap["d"]

        speed = self.engine.runSpeed if self.keyMap["shift"] else self.engine.walkSpeed
        self.player.update_animation(speed, grounded, moving)

        target = self.actor.getPos()
        yaw_rad = radians(self.camera_yaw)
        pitch_rad = radians(self.camera_pitch)
        cam_x = target.x - sin(yaw_rad) * self.camera_distance * cos(pitch_rad)
        cam_y = target.y - cos(yaw_rad) * self.camera_distance * cos(pitch_rad)
        cam_z = target.z + self.camera_height + sin(pitch_rad) * self.camera_distance * 0.8
        self.camera.setPos(cam_x, cam_y, cam_z)
        self.camera.lookAt(target + Vec3(0, 0, 1.5))
        return Task.cont

if __name__ == "__main__":
    engine = load_engine()
    app = ThirdPersonGame(engine)
    app.run()
