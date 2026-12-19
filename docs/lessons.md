# Take the wrong turn

Can you fit both wings on the page? The learner picks Portrait and crops off part of the moth. Waymoth has to notice, show the way back and wait for evidence that the learner opened the preview.

These are unedited frames from [the offscreen test](../tests/print_lesson.py). It renders the production [Waymoth controls](../waymoth/overlay_qml/Surface.qml) over a small Qt form. The test calls that form’s buttons directly, without sending desktop input. Tesseract reads the form pixels. The guide gets no widget state, button events or answer key from the form. The moth is generated artwork. The interface and the change in crop are rendered by the app.

### 1. Find Landscape

![Page setup with neither orientation selected. Amber corners briefly mark Landscape. The local lesson bar shows step one of two, time remaining, Pause and Stop.](evidence/find.png)

### 2. Choose the wrong orientation

![Portrait is selected and the form reads “Portrait selected”. Waymoth says “Try Landscape instead” and marks Landscape again.](evidence/recover.png)

### 3. Correct it

![Landscape selected. Both wings now fit. The lesson advances to step two and marks Print preview.](evidence/advance.png)

### 4. Open the preview

![The app opens a wide preview. Waymoth clears the marker and reports “Preview ready. You did it.”](evidence/finish.png)

The guide verified two **visible lines**. The test went further: it inspected the form’s stored orientation and open preview independently and counted zero Waymoth clicks and zero provider requests. No printer, desktop session or model was involved.

## Reproduce the frames

With the [source and test dependencies](../CONTRIBUTING.md), including PySide6, DejaVu Sans, Tesseract and English data:

```sh
python3 -m tests.print_lesson
```

For PNGs, append an unused output directory, for example `python3 -m tests.print_lesson deliverables/my-lesson`. The test writes `find.png`, `recover.png`, `advance.png` and `finish.png` there. It forces Qt’s offscreen software backend. This does not test compositor focus, real capture, pointer routing or whether a live highlight appears in the next capture.

## Teach from one image

You can skip writing the triples below. In a **disposable Hyprland session**, choose a configured vision provider and state your goal. This example assumes [an existing Ollama setup](guide.md#choose-a-provider). It is **not** the offline demo.

```sh
waymoth run 'Show me how to open a landscape preview' --coach ollama
```

`--coach` sets teach mode and checks the named provider against the running configuration. It does not start a model server or switch providers. `pi`, `openai`, `codex` and `ollama` use the same plan format. No `--local-only`, `--point`, `--expect-text`, hand-written `--lesson` or input mode can be combined with it.

1. **Pick**, then read the **Share** card. It should offer one image to the named provider followed by 30 seconds of local OCR, with no input. The provider sees the goal, context and one marked image. A server on this machine can still forward them.
2. The coach can ask a question, give a **Smart hint** or propose a lesson of up to four steps. Each lesson step gives a label, confirmation, known detour and short reason. Waymoth rejects action requests, missing or ambiguous first labels, stale frames and confirmations already present at the start. Later steps are suggestions, not guaranteed matches.
3. Click **Why?** to see the current reason. A redraw won’t dismiss it if the advice is still the same. **Hint** restores the instruction and asks for the marker again on the next local check. Neither makes another provider request. A recognised detour can move the guide back a step. The coach cannot infer every unexpected state or verify the meaning of a status message.
4. **Pause** stops observation. **Mic** pauses first and requires Record for one local utterance. Say “why?” or “repeat” to use the existing plan, not a new image. Continue needs Pick and Share; the coach keeps your place only on the same window and layout. A different goal discards the plan and requires fresh consent before another image. You can also use `waymoth prompt 'Why?'` or `waymoth prompt 'Actually, show me the other layout'`. Use **Stop** for immediate cancellation, not speech.

### Smart hint

Suppose you need the section on a slipping belt. The index lists **Cedar** next to “Belt loses grip under load”, but there’s no way to tell what the next page will say. The coach can point to **Cedar** and explain the choice without predicting a result. If the choice itself is unclear, it should ask what’s missing instead.

A Smart hint has no progress bar, wrong-turn check or success message. The marker belongs to the image you shared. Even a harmless redraw can clear it. If the original pixels return, Waymoth checks the label again before marking it. **Why?** and **Hint** stay local. Check the outcome yourself, or ask for **Another way** if you need more help. Only a fresh Pick and Share can send another image.

### When you lose the control

If the current target is **Inventory**, try `waymoth prompt 'Where is Inventory?'`, `waymoth prompt 'I can’t see it'` or `waymoth prompt 'Why Inventory?'`. These short questions stay in the current coaching step. Waymoth recognises specific phrases, not arbitrary conversation. A different request such as “Show me how to export” needs a fresh Pick and Share.

When you ask again, Waymoth waits for the next observation. It can mark the same spot if the pixels still match. In a full lesson, if they changed, it reads them again and checks they stayed put. If the control is gone it leaves the marker off. On a known wrong turn it can name a return point, such as **Current stock**, when it previously saw that text and **Open summary** together. It does not click back for you.

A repeat won’t extend the 30-second share. While paused, you get text only. Continue requires Pick and Share, and a result interrupted by Pause must be checked again before it counts.

![Why view from the offscreen coach. The bar explains that Landscape keeps both wings in view. Hint, Pause, Mic and Stop are available.](evidence/coach/why.png)

**What ran here:** `python3 -m tests.print_lesson --coach` uses a scripted provider response, real OCR, the production overlay and an independent form check. [A second fixture](../tests/test_coach.py) exercises a photo comparison task, voice redirection and interruption using test doubles. Neither measures a live model’s ability to devise a correct plan. The terminal practice command `waymoth demo` uses no model, OCR or desktop integration.

## Find another way

**Where is it?** checks the old route locally. **Another way** asks for a different route to the same goal. The button appears when a local check can’t find the current control. On a narrow screen it reads **Stuck?** You can also say “I’m stuck” after **Mic → Record**, or use `waymoth prompt 'Find another way'` during an established coach lesson.

![The Print preview button has disappeared. The guide offers Another way, without marking a guessed location.](evidence/coach/missing.png)

1. The old checks stop. **Pick** the same window. Check the destination, model and rectangle. Pick alone sends nothing.
2. **Share** allows one new image and the current goal to go to the same provider. The 30-second limit for this route includes planning. The provider gets no previous screenshots or lesson transcript from Waymoth.
3. Waymoth checks that the proposed first label is different from the blocked one, is unique and still visible, and that no proposed confirmation is already on screen. Only then can the new plan replace the old one. You still operate the app.

![Share asks for one image, names the provider and model, and shows the exact screen region. Back and Stop are available.](evidence/coach/share.png)

![The coach has checked Page options locally and placed the amber marker over the button.](evidence/coach/route.png)

![The learner opened Page options. Waymoth marks Show proof as the second step.](evidence/coach/proof.png)

**Back** on a wide review or `waymoth pause` leaves the old lesson paused. **Continue** needs a new Pick and local Share. The same fallback applies if the replacement is invalid, stale or unclear. **Stop** ends the session. A different goal starts a new review instead. There is no replanning for manual lessons or `--local-only`.

Reproduce this branch with `python3 -m tests.print_lesson --reroute`. The test replaces Print preview with a different two-step layout, presses the real overlay controls offscreen, and checks that the form opened a landscape preview. Both plans are scripted. This tests the consent and checking path, not whether a live model would find this route.

## Write a lesson

A step uses three **distinct labels**: a target, a visible confirmation and a known detour. Choose a confirmation that appears only after success. A button that always reads “Save” tells you nothing about whether anything was saved.

This example is the recipe used above. It illustrates the **desktop CLI**, not an offline test. It requires [desktop setup](guide.md#point-at-a-label-locally) and a disposable native window that actually shows these lines. It does not launch a print dialog.

```sh
waymoth run 'Check page orientation' --mode teach --local-only \
  --lesson 'Landscape' 'Landscape selected' 'Portrait selected' \
  --lesson 'Print preview' 'Preview ready' 'Preview closed'
```

- Supply 1–8 steps. Use unique, printable labels of 1–48 characters with no leading or trailing spaces. Case and punctuation matter. This is data, not a shell or a macro. No plugin, action or file path is executed by the lesson reader.
- **Pick** one window. The **Share** card must say local OCR, repeated checks, 30 seconds and no input. If it does not, Stop. Each new Share of a hand-written lesson starts at step one. Pause or Stop revokes the current observation. Continue requires a fresh Pick and Share.
- The bar shows the current step, hint and time left. Move your mouse normally. The amber marker appears briefly so it can clear before another check. The guide samples again, skips OCR on identical frames and checks the pixels a second time before using a new reading. This is polling, not video or instant change notification.
- Confirmations and detours must match whole lines with every word at confidence 85 or higher. A recognised earlier detour can send you back. Ambiguous lines, conflicting results or simultaneous current and future confirmations stop the lesson. A changed window or display invalidates the observation.
- **Small tabs:** if OCR groups a single-word target with a vertical divider, the guide can enlarge that part of the same image 3× and check it once. It needs a unique word, exact case and confidence of at least 85 on the second reading. This can locate a teaching target, never confirm progress, trigger a detour or authorise input. It doesn’t change `--point` or `--expect-text`. [Calc results](../BENCHMARK.md#finding-a-calc-tab)
- Don’t mix lessons with `--point`, `--expect-text` or another mode. Stop before changing tasks. A lesson does not send pixels to a provider or approve input. The local status feed can contain your labels, progress and hints. Don’t use sensitive text.

**Limits:** A confirmation already visible when a step begins can count. A stale status, malicious text or OCR error can mislead the guide. It cannot detect arbitrary mistakes, follow an icon without a label, or prove that a file was saved, a job was printed or a transaction went through. Check the application itself.

[Back to Waymoth](../README.md) · [How observation works](../waymoth/lesson.py) · [Guardrails](../SECURITY.md)
