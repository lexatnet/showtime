from app.beat.beat_receptor import BeatReceptor
from app.beat.beat import Beat


class ConsoleBeatReceptor(BeatReceptor):

    def print(self, val):
        # print(val, end="\r")
        print(val)

    def recept_beat(self, beat: Beat):
        self.print(f"Beat(pattern_part={beat.part}, pattern_accent={beat.accent})")
