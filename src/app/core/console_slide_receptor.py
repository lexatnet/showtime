from app.beat.beats_receptor import BeatsReceptor
from app.beat.beat import Beat


class ConsoleBeatReceptor(BeatsReceptor):

    def print(self, val):
        # print(val, end="\r")
        print(val)

    def recept_beat(self, beat: Beat):
        self.print(f"Beat(pattern_part={beat.part}, pattern_accent={beat.accent})")
