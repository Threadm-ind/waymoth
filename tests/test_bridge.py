"""Run the actual NDJSON bridge with a temporary, credential-free fake module."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from waymoth import config
from waymoth.brain import Brain, BrainError

FAKE = """
exports.ModelRuntime = {
  async create() {
    return {
      getModel(provider, id) { return provider === 'fixture' && id === 'vision' ? {input:['image']} : null },
      async *streamSimple(model, context, opts) {
        if (opts.reasoning !== 'low') throw Error('unexpected reasoning');
        const input = context.messages[0].content[0].text;
        yield {type:'text_delta',delta:'{"key":"TAB"}'};
        if (input === 'drop') throw Error('private output');
        yield {type:'done',reason:input,message:{usage:{input:120,output:6,cacheRead:42,totalTokens:168}}};
      }
    };
  }
};
"""


class Bridge(unittest.TestCase):
    def test_pi_launcher_discovery_and_bad_override_never_falls_back(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {}, clear=True),
        ):
            root = Path(tmp) / "@earendil-works/pi-coding-agent"
            cli = root / "dist/bundle/cli.js"
            cli.parent.mkdir(parents=True)
            (root / "dist/index.js").touch()
            cli.touch(mode=0o700)
            (Path(tmp) / "pi").symlink_to(cli)
            os.environ["PATH"] = tmp
            self.assertEqual(config.pi_root(), root)
            for bad_path in (".", "", str(root / "missing")):
                os.environ["WAYMOTH_PI_ROOT"] = bad_path
                with patch("subprocess.Popen") as spawn:
                    with self.assertRaisesRegex(BrainError, "WAYMOTH_PI_ROOT"):
                        Brain().start()
                    spawn.assert_not_called()

    def test_persistent_runtime_reports_usage_and_truncation_no_fallback(self):
        with tempfile.TemporaryDirectory(prefix="runtime # ") as tmp:
            root = Path(tmp) / "dist"
            root.mkdir()
            (root / "index.js").write_text(FAKE)
            env = {
                "HOME": tmp,
                "PATH": os.defpath,
                "WAYMOTH_PI_ROOT": tmp,
                "WAYMOTH_MODEL": "fixture/vision",
                "WAYMOTH_EFFORT": "low",
            }
            with patch.dict(os.environ, env, clear=True):
                b = Brain()
                try:

                    def reply(prompt):
                        h = b.stream(
                            "fixture", prompt, [], model="fixture/vision", effort="low"
                        )
                        events = []
                        for ev in h:
                            events.append(ev)
                            if ev["type"] == "error":
                                break
                        return events

                    good = reply("stop")
                    self.assertEqual(good[-1]["usage"]["totalTokens"], 168)
                    self.assertEqual(good[-1]["reason"], "stop")
                    pid = b._proc.pid
                    self.assertEqual(reply("length")[-1]["reason"], "length")
                    fail = reply("drop")
                    self.assertEqual(fail[-1]["type"], "error")
                    self.assertNotIn("private output", str(fail))
                    self.assertEqual(b._proc.pid, pid)
                    self.assertFalse(b._queues)
                finally:
                    b.close()
