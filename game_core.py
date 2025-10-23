from direct.showbase.ShowBase import ShowBase
from panda3d.core import (
    DirectionalLight, AmbientLight, Vec3, Vec4,
    Texture, TextureStage, CardMaker,
    GeomVertexFormat, GeomVertexData, GeomVertexWriter,
    Geom, GeomTriangles, GeomNode, Filename, WindowProperties
)
from direct.task import Task
from math import sin, cos, radians
import requests, tempfile, os, struct
from player_animations import PlayerController

class ThirdPersonGame(ShowBase):
    def __init__(self, engine):
        super().__init__()
        self.disableMouse()
        self.engine = engine
        from panda3d.core import CollisionTraverser
        self.cTrav = CollisionTraverser("mainTraverser")
        self.player = PlayerController(self)
        self.taskMgr.doMethodLater(0.1, self.lock_mouse, "lock_mouse")
        self.create_castle()

        cm = CardMaker("ground")
        cm.setFrame(-100, 100, -100, 100)
        ground = self.render.attachNewNode(cm.generate())
        ground.setP(-90)
        ground.setPos(0, 0, 0)

        tex = None
        try:
            texture_url = "https://i.pinimg.com/736x/6f/7c/c4/6f7cc449361f10de0fbc73d91e22aab1.jpg"
            tmp_file = os.path.join(tempfile.gettempdir(), "terrain_texture.jpg")
            r = requests.get(texture_url, timeout=10)
            r.raise_for_status()
            with open(tmp_file, "wb") as f:
                f.write(r.content)
            panda_path = Filename.fromOsSpecific(tmp_file)
            tex = self.loader.loadTexture(panda_path)
        except: pass
        if tex:
            ground.setTexture(tex)
            ground.setTexScale(TextureStage.getDefault(), 50, 50)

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

        self.keyMap = {"w": False, "s": False, "a": False, "d": False, "shift": False, "space": False}
        for key in ["w","s","a","d"]:
            self.accept(key, self.updateKeyMap, [key, True])
            self.accept(key+"-up", self.updateKeyMap, [key, False])
        self.accept("shift", self.updateKeyMap, ["shift", True])
        self.accept("shift-up", self.updateKeyMap, ["shift", False])
        self.accept("space", self.updateKeyMap, ["space", True])
        self.accept("space-up", self.updateKeyMap, ["space", False])

        props = self.win.getProperties()
        self.center_x = props.getXSize() // 2
        self.center_y = props.getYSize() // 2
        self.mouse_active = True

        self.taskMgr.add(self.update, "update")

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
    

    def create_castle(self):
        for i in range(-3, 4):
            for j in range(-3, 4):
                if abs(i) == 3 or abs(j) == 3:
                    wall = self.create_block(i * 4, j * 4, 2)
                    wall.setScale(2, 2, 3)

        tower = self.create_block(0, -20, 4)
        tower.setScale(4, 4, 8)

    def create_block(self, x, y, z):
        cm = CardMaker("block")
        cm.setFrame(-1, 1, -1, 1)
        node = self.render.attachNewNode(cm.generate())
        node.setP(-90)
        node.setPos(x, y, z)
        node.setColor(0.6, 0.5, 0.45, 1)
        return node

