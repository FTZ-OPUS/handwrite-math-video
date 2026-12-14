"""One-command CLI to generate a handwritten exam-sheet math solution video."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "handwrite_engine"))
from kimi_storyboard import generate_handwrite_video, build_strokes_from_storyboard
from renderer import render_handwriting_video


def main():
    parser = argparse.ArgumentParser(description="Generate stroke-by-stroke handwritten math exam videos.")
    parser.add_argument("--title", default="数学解题演示", help="Header title")
    parser.add_argument("--stem", default="", help="Problem statement (Chinese + $LaTeX$)")
    parser.add_argument("--sol", default="", help="Optional reference solution")
    parser.add_argument("--storyboard", default="", help="Skip LLM and render directly from a storyboard JSON file")
    parser.add_argument("--out", default="output.mp4", help="Output MP4 path")
    parser.add_argument("--fps", type=int, default=24, help="Frames per second (default: 24)")
    args = parser.parse_args()

    if args.storyboard:
        sb = json.loads(Path(args.storyboard).read_text(encoding="utf-8"))
        strokes, header, problem = build_strokes_from_storyboard(sb)
        render_handwriting_video(
            strokes=strokes,
            out_mp4=args.out,
            header_title=header,
            problem_text=problem,
            fps=args.fps,
            tail_hold=2.4,
            silent=True,
        )
        print(f"Done (from storyboard): {args.out}")
        return

    if not args.stem:
        parser.error("Provide either --stem or --storyboard")

    generate_handwrite_video(
        exercise_label=args.title,
        stem=args.stem,
        reference_sol=args.sol,
        out_mp4=args.out,
        progress_cb=lambda stage, pct: print(f"  [{stage}] {pct}%", flush=True),
    )
    print(f"Done: {args.out}")


if __name__ == "__main__":
    main()
