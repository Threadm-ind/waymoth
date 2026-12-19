![Waymoth — a charcoal moth lifts a crimson underwing as it flies towards a pinpoint of light.](docs/brand/waymoth.jpg)

# You keep the mouse.

Waymoth is an open-source desktop guide for **Linux on Hyprland**. It spots a wrong turn, points to the next control and explains why. **You do the clicking.**

![Portrait crops a moth’s wing. Waymoth explains Landscape. When Print preview disappears, the learner approves a new route through Page options and Show proof.](docs/evidence/waymoth-demo.gif)

**29 seconds, zero Waymoth clicks.** Halfway through, the button disappears. Watch the learner ask for **Another way**. The overlay and Tesseract run for real in an offscreen practice app. The learner and both plans are scripted. [Read the steps without animation](docs/lessons.md) · [Live AI results and misses](BENCHMARK.md#live-replanning-results) · [Free experimental release](https://github.com/Threadm-ind/waymoth/releases/tag/v0.3.0.dev1)

## Try it offline

From the unpacked source directory with Python 3.11+ and Pillow 10.1+:

```sh
python3 -m waymoth.cli demo
```

Press **1** for the wrong turn, **?** to ask why, then **2** and **3** to open the landscape preview. Press **q** to stop. Installed already? Use `waymoth demo`. No account, display or service needed.

The terminal uses the same lesson logic with simulated labels. To install the [experimental wheel](https://github.com/Threadm-ind/waymoth/releases) instead, download `waymoth-0.3.0.dev1-py3-none-any.whl` and run these commands in its directory. Pip may download Pillow.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ./waymoth-0.3.0.dev1-py3-none-any.whl
waymoth demo
```

[Desktop requirements](docs/guide.md#point-at-a-label-locally) · [Install from source](docs/guide.md#optional-setup) · [What was measured](BENCHMARK.md)

## Teach me from this screen

Ask in plain language instead of writing a lesson. The opt-in **coach** sends one image and your goal to the provider you name after Pick and Share. It checks the proposed first label against the window. A full lesson follows your progress locally for up to 30 seconds. If the first choice is clear but the outcome is uncertain, a [Smart hint](docs/lessons.md#smart-hint) can point to the label without claiming you finished. **Why?** uses the explanation already in the plan. Missed the marker? Ask [“Where is it?”](docs/lessons.md#when-you-lose-the-control) and Waymoth checks the window again before pointing. Changing the goal requires fresh consent.

**Button gone?** Ask [“Find another way”](docs/lessons.md#find-another-way). Waymoth stops looking, asks you to pick the same window and waits for permission to send one new image. It checks the new starting point locally before replacing your lesson.

The coach works best with clear labels and visible results. In [eight solvable replanning tests](BENCHMARK.md#live-replanning-results), only two reached a verified result. Smart hint then helped on three Writer examples, but also pointed to an irrelevant spreadsheet tab. Check the advice before acting. Waymoth is free. Your chosen model provider may charge for requests. [How to try it and what leaves the machine](docs/lessons.md#teach-from-one-image)

## A marker can move. Permission can’t.

If a label moves while Waymoth is reading it, the guide can look again and mark the new spot. A pending click works differently. Move the button, change its text or replace the window and the old proposal is discarded. Waymoth never redirects your approval to the new spot.

Run `python3 -m tests.demo` for a scripted replay. When Enable changes to Delete, expect **“Screen changed. Action discarded.”** Only a fresh, unchanged attempt gets a simulated click.

In seven matched offline trials, the old guide missed the moved marker every time. This build found it **7/7**. Neither build clicked the replacement Delete button. [The before and after results](BENCHMARK.md) include the misses, takeover failures, Stop timings and memory cost. These aren’t live desktop speeds.

## Choose how much help you want

- **Find a label.** `--point` draws a box around one exact line. No provider or input permission needed.
- **Teach a task.** Give each step three lines of text: what to find, what confirms it and what a wrong turn looks like. [Write your own lesson](docs/lessons.md#write-a-lesson) without plugins or executable scripts.
- **Ask about a window.** Choose Pi, Ollama, an OpenAI-compatible endpoint or Codex. `watch` explains, `show` points and `teach` gives you a step to practise. [Provider setup](docs/guide.md#choose-a-provider)
- **Review an action.** `work` yields after one input. `do` can look again and propose the next one. Every physical action needs a fresh **Allow once**. There’s no “allow the rest”.

## Before sharing a window

**Experimental · 0.3.0.dev1.** We tested local guidance in [LibreOffice Calc on isolated Hyprland](BENCHMARK.md#finding-a-calc-tab) with a synthetic workbook. Use a disposable session with non-sensitive data. Other desktops, live input and real microphone use are unverified. Don’t use it on browsers, credentials, payments or private messages.

1. **Pick** a focused window. This identifies the target without taking a screenshot.
2. **Share** after checking the rectangle and destination. Local lessons check that region repeatedly for up to 30 seconds. Model tasks can send its visible pixels and your prompt to the selected provider. A popup can be in those pixels.
3. **Allow once** only if the action, text and target are right. **Stop** cancels pending work. It cannot undo input already sent.

Use `--local-only` to refuse model use, even after a correction. `--dry-run` blocks physical input, **not** model requests. An explicit screenshot can still leave through its caller. [Security and privacy](SECURITY.md) · [Setup, voice, MCP and troubleshooting](docs/guide.md)

## How it compares

Waymoth is an independent alternative to OpenAI’s Skydive, not an OpenAI product. Skydive describes talking and acting at the same time. Waymoth takes one recording at a time. Its strongest trick is narrower: it can spot a known wrong turn locally and let **you** finish the job.

[Read the source comparison](COMPARISON.md) for 19 projects and forks, including the guided tours, OCR and takeover work that informed this build. [Contribute a tricky case](CONTRIBUTING.md) or [report a security concern privately](SECURITY.md#reporting-a-suspected-vulnerability).

Copyright © 2026 Alex Evoy. [GNU GPL version 3 only](LICENSE), without warranty. External tools, models and services have their own terms.
