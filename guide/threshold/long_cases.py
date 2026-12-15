"""Write literal and comparison pairs for the long decimal trial to stdout."""
from fractions import Fraction
import sys


def cases():
    for i in range(24):
        k = 151 + i
        # Around k in [128, 256) one binary64 step equals 2^-45.
        direction = 1 if i % 2 == 0 else -1
        digits = (800, 801, 850, 990)[i // 6]
        shift = (-1, 0, 1)[(i // 2) % 3]
        scale = 10 ** (digits - 3)
        n = k * scale + direction * ((scale >> 46) + shift)
        text = str(n)
        if digits == 990:
            text += "e-" + str(digits - 3)
        else:
            text = text[:3] + "." + text[3:]
        assert Fraction(text) == Fraction(n, scale)
        yield text, ("<=" if direction > 0 else ">="), k


if __name__ == "__main__":
    for token, op, limit in cases():
        sys.stdout.buffer.write(f"{token}\n{token}{op}{limit}\n".encode("ascii"))
