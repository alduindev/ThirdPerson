from panda3d.core import (
    GeomVertexFormat, GeomVertexData, GeomVertexWriter,
    GeomTriangles, Geom, GeomNode, Vec4, Filename,
    CollisionNode, CollisionSphere, CollisionRay,
    CollisionHandlerPusher, CollisionHandlerQueue, CollideMask
)
from direct.actor.Actor import Actor
import requests, tempfile, os


class PlayerController:
    def __init__(self, base):
        self.base = base
        self.actor = None
        self.state = "idle"
        self.jump_animating = False
        self.cTrav = self.base.cTrav
        self.ground_handler = CollisionHandlerQueue()
        self.pusher = CollisionHandlerPusher()

    def load_or_fallback_actor(self):
        try:
            base_url = "https://raw.githubusercontent.com/panda3d/panda3d/master/samples/roaming-ralph/models"
            tmpdir = tempfile.gettempdir()

            model_path = os.path.join(tmpdir, "ralph.egg.pz")
            walk_path = os.path.join(tmpdir, "ralph-walk.egg.pz")
            run_path = os.path.join(tmpdir, "ralph-run.egg.pz")

            for name, file in [
                ("ralph.egg.pz", model_path),
                ("ralph-walk.egg.pz", walk_path),
                ("ralph-run.egg.pz", run_path),
            ]:
                if not os.path.exists(file):
                    r = requests.get(f"{base_url}/{name}", timeout=10)
                    r.raise_for_status()
                    with open(file, "wb") as f:
                        f.write(r.content)

            actor = Actor(
                Filename.fromOsSpecific(model_path),
                {
                    "walk": Filename.fromOsSpecific(walk_path),
                    "run": Filename.fromOsSpecific(run_path),
                },
            )
            actor.setScale(0.4)
            actor.setZ(0)
            actor.setH(0)
            actor.setTransparency(True)
            actor.setColorScale(1, 1, 1, 1)
            actor.setShaderAuto()
            self.actor = actor

            self._setup_collisions(actor)
            self._color_parts()
            return actor

        except Exception as e:
            return self.create_player_block()

    def _setup_collisions(self, actor):
        try:
            body = CollisionNode('player')
            body.addSolid(CollisionSphere(0, 0, 1, 1))
            body.setFromCollideMask(CollideMask.bit(0))
            body.setIntoCollideMask(CollideMask.allOff())
            body_np = actor.attachNewNode(body)

            self.pusher.addCollider(body_np, actor)
            self.cTrav.addCollider(body_np, self.pusher)

            ray = CollisionRay()
            ray.setOrigin(0, 0, 10)
            ray.setDirection(0, 0, -1)
            ground_col = CollisionNode('playerRay')
            ground_col.addSolid(ray)
            ground_col.setFromCollideMask(CollideMask.bit(0))
            ground_col.setIntoCollideMask(CollideMask.allOff())
            self.ground_col_np = actor.attachNewNode(ground_col)
            self.cTrav.addCollider(self.ground_col_np, self.ground_handler)
        except Exception as e:
            print(e)

    def _color_parts(self):
        try:
            if self.actor.find("**/hair"):
                self.actor.find("**/hair").setColor(Vec4(0.05, 0.05, 0.05, 1))

            for part in ["**/face", "**/skin", "**/hands", "**/arms"]:
                node = self.actor.find(part)
                if not node.isEmpty():
                    node.setColor(Vec4(1.0, 0.78, 0.72, 1))

            for part in ["**/shirt", "**/body", "**/pants"]:
                node = self.actor.find(part)
                if not node.isEmpty():
                    node.setColor(Vec4(0.05, 0.05, 0.05, 1))

            for part in ["**/shoes", "**/boots"]:
                node = self.actor.find(part)
                if not node.isEmpty():
                    node.setColor(Vec4(0, 0, 0, 1))

            if self.actor.find("**/eyes"):
                self.actor.find("**/eyes").setColor(Vec4(0.35, 0.2, 0.1, 1))
        except Exception as e:
            print(e)

    def update_animation(self, speed, grounded, moving):
        if not self.actor or not hasattr(self.actor, "getAnimNames"):
            return
        if not moving:
            self.set_state("idle")
            return
        if not grounded:
            self.set_state("jump")
        else:
            if speed > 9:
                self.set_state("run")
            else:
                self.set_state("walk")

    def set_state(self, new_state):
        if new_state == self.state:
            return
        self.state = new_state
        try:
            self.actor.stop()
            if new_state == "idle":
                self.actor.pose("walk", 1)
            elif new_state == "walk":
                self.actor.loop("walk")
            elif new_state == "run":
                self.actor.loop("run")
            elif new_state == "jump":
                if not self.jump_animating:
                    self.jump_animating = True
                    self.actor.scaleInterval(0.15, 0.45).start()
                    self.base.taskMgr.doMethodLater(0.3, self.reset_jump, "reset_jump")
        except Exception as e:
            print(e)

    def reset_jump(self, task):
        if not self.actor:
            return task.done
        self.actor.scaleInterval(0.2, 0.4).start()
        self.jump_animating = False
        self.state = "idle"
        return task.done
