import json, tempfile, threading, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
import run


def example():
    return dict(
        problem="x+2=5",
        lines=[
            dict(kind="display", content="x=5-2", speech="两边减二"),
            dict(kind="final", content="x=3", speech="得到三"),
        ],
    )


class Tests(unittest.TestCase):
    def test_sketch(self):
        row = run.diagram(
            dict(
                kind="sketch",
                shape="rectangle",
                top="x",
                right="18-x",
                speech="画长方形",
            )
        )
        self.assertEqual(len(row["elements"]), 6)
        self.assertRaises(ValueError, run.clean, r"\unsupported{x}")

    def test_review_retry(self):
        started = threading.Event()

        def voice(sb, folder):
            started.set()
            return [folder], [1]

        verdicts = iter([False, True])

        def ask(route, task, img, review=False):
            if not review:
                return example()
            if not started.wait(3):
                raise RuntimeError("speech did not overlap")
            started.clear()
            return {"ok": next(verdicts)}

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            run, "ask", ask
        ), patch.object(run.b, "_synthesize_line_audios", voice):
            sb, (paths, ds) = run.solve("test", None, Path(tmp), True)
            self.assertFalse((Path(tmp) / "voice-0").exists())
            self.assertEqual(Path(paths[0]).name, "voice-1")

    def test_video(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            run, "solve", return_value=(example(), ([], []))
        ):
            d = Path(tmp)
            (d / "input.json").write_text(json.dumps(dict(prompt="x+2=5", dub=False)))
            run.run(d)
            stream = json.loads(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-show_streams",
                        "-of",
                        "json",
                        str(d / "result.mp4"),
                    ]
                )
            )["streams"][0]
            self.assertEqual(
                (stream["width"], stream["height"], stream["r_frame_rate"]),
                (1920, 1080, "24/1"),
            )


if __name__ == "__main__":
    unittest.main()
