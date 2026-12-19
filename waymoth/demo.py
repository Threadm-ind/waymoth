"""Practice in the terminal. No client, model, screen, mic or input controller."""

from .lesson import Lesson

PRINT_PLAN = [
    [
        "Landscape",
        "Landscape selected",
        "Portrait selected",
        "Landscape keeps both wings in view.",
    ],
    [
        "Print preview",
        "Preview ready",
        "Preview closed",
        "Preview lets you check the layout without printing.",
    ],
]


def practice():
    print("Waymoth  /  Offline practice")
    print("Fit both wings of a moth on one page. Try Portrait first.")
    print("Simulated controls and labels. No screen access, model or printer.")
    guide = Lesson.from_plan(PRINT_PLAN, None)
    guide.begin()
    orientation = None
    status = "Choose orientation"
    while True:
        guide.update(dict.fromkeys(["Landscape", "Print preview", status], True))
        if guide.index == len(guide.steps):
            if orientation != "Landscape" or status != "Preview ready":
                raise RuntimeError("The practice form did not confirm the layout")
            print("Landscape preview open. You did it. Nothing was printed.")
            return 0
        print(f"\nPage setup  /  {status}")
        print(f"Step {guide.index + 1} of {len(guide.steps)}: {guide.hint}")
        print("[1] Portrait   [2] Landscape   [3] Print preview   [?] Why   [q] Stop")
        try:
            choice = input("Your turn: ").strip().casefold()
        except (EOFError, KeyboardInterrupt):
            print("\nPractice stopped.")
            return 0
        if choice in ("q", "quit", "stop", "exit"):
            print("Practice stopped.")
            return 0
        if choice in ("?", "why", "why?"):
            print(guide.why)
        elif choice in ("1", "portrait", "2", "landscape"):
            orientation = "Portrait" if choice in ("1", "portrait") else "Landscape"
            status = orientation + " selected"
        elif choice in ("3", "preview", "print preview"):
            if orientation == "Landscape":
                status = "Preview ready"
            else:
                print("Pick Landscape before opening the preview.")
        else:
            print("Choose 1, 2 or 3. Ask why with ? or stop with q.")
