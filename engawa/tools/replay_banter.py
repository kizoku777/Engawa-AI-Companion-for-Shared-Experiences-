"""Replay saved DeepSeek duo batches without network calls or logging dialogue.

Run from engawa/ with the research checkout's research/multi-character-dialogue path.
The A7 research schema uses lines, while the app uses events with reply_to.
"""
import argparse
import base64
import collections
import json
from pathlib import Path
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "app/src/main/java/dev/engawa/dialogue"
HARNESS = """
package dev.engawa.dialogue;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
public class Replay {
    public static void main(String[] args) throws Exception {
        var reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String input;
        while ((input = reader.readLine()) != null) {
            String raw = new String(Base64.getDecoder().decode(input), StandardCharsets.UTF_8);
            var original = A7DialogueParser.parseOutput(raw, "duo");
            var recovered = A7DialogueParser.parseOutput(BanterResponse.unwrap(raw), "duo");
            boolean both = recovered.lines.stream().anyMatch(l -> l.speaker.equals("A"))
                    && recovered.lines.stream().anyMatch(l -> l.speaker.equals("B"));
            boolean shortBatch = both && recovered.lines.size() <= 3
                    && recovered.lines.stream().map(l -> l.text).distinct().count() == recovered.lines.size();
            System.out.println(original.strictParse + " " + recovered.strictParse + " " + both + " " + shortBatch);
        }
    }
}
"""


def replay(directory, path):
    rows = [r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r["mode"] == "duo"]
    data = "\n".join(base64.b64encode(r["assistant_text"].encode()).decode() for r in rows) + "\n"
    output = subprocess.run(["java", "-cp", directory, "dev.engawa.dialogue.Replay"],
                            input=data, text=True, capture_output=True, check=True)
    counts = collections.Counter(total=len(rows))
    for row, result in zip(rows, output.stdout.splitlines(), strict=True):
        strict, recovered, both, short = (x == "true" for x in result.split())
        counts.update(k for k, ok in [
            ("timeout", row["timed_out"]), ("empty", not row["assistant_text"].strip()),
            ("strict", strict), ("recorded_mismatch", strict != row["strict_parse"]),
            ("accepted", recovered), ("regression", strict and not recovered),
            ("both", both), ("both_at_most_3_unique", short),
            ("new_both", both and not strict)
        ] if ok)
    print(path.name, json.dumps(counts, sort_keys=True))
    if counts["regression"]:
        raise SystemExit("Strict input lost")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research", type=Path)
    root = parser.parse_args().research
    with tempfile.TemporaryDirectory() as directory:
        harness = Path(directory) / "Replay.java"
        harness.write_text(HARNESS, encoding="utf-8")
        sources = [SOURCE / (name + ".java") for name in ("A7DialogueParser", "A3DialogueEvent", "BanterResponse")]
        subprocess.run(["javac", "-encoding", "UTF-8", "-d", directory, *sources, harness], check=True)
        for name in ("stage_a7/data/deepseek_raw.jsonl", "stage_a7_2/data/deepseek_banter.jsonl"):
            replay(directory, root / name)


if __name__ == "__main__":
    main()
