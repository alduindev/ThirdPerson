from engine_cpp_builder import load_engine
from game_core import ThirdPersonGame

if __name__ == "__main__":
    engine = load_engine()
    app = ThirdPersonGame(engine)
    app.run()
