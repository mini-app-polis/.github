"""The fixture's scheduled job: one run, which reports the version it ran."""

VERSION = "0.0.0"


def run() -> dict[str, str]:
    return {"status": "done", "version": VERSION}


if __name__ == "__main__":
    print(run())
