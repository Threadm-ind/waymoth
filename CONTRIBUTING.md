# Contributing

Start with `python3 -m tests.demo` from the source root. It uses the real proposal and review logic with a synthetic window. A useful first contribution is a reproducible case where the guide misses a target, accepts a stale observation or prevents a legitimate action.

## Check a change

Use Python 3.11+ with Pillow 10.1+ and `evdev` (the `input` extra), Node.js, Tesseract and English trained data. The input tests use fake devices and need no device permissions. Node runs a temporary fake Pi package. Optional overlay checks need PySide6 and Qt 6; QML lint also needs the Quickshell module imports. See [the benchmark](BENCHMARK.md#repeat-locally) for the extra commands.

```sh
python3 -W default -m unittest discover -s tests
python3 -m tests.test_boundaries
```

For [local lessons](docs/lessons.md), run `python3 -m tests.print_lesson` with PySide6, DejaVu Sans and English Tesseract data. Add a case that proves the result from app state rather than a model reply. Keep generated artwork out of product captures. If a test checks canonical paths, use a resolved temporary directory rather than a symlink.

## Optional process check

Run `python3 -m tests.idle` only when you want to exercise process startup and teardown.

The idle probe launches a private dry-run daemon with no overlay, checks CLI and MCP responses, and shuts down only that daemon. Do not test on real accounts or attach recordings of a personal desktop. Report the version, relevant package versions and the smallest synthetic case that reproduces the issue. Report security issues [privately](SECURITY.md#reporting-a-suspected-vulnerability).

Keep physical actions behind daemon validation, keep local-only paths free of inference, and test cancellation as well as success. Include a regression check for behavioural changes. Document any new external service, data flow or permission before proposing it. Submit only work you can license under [GPL-3.0-only](LICENSE) and identify any third-party material and its licence.
