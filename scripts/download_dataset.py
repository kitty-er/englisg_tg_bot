
"""Download the public IELTS dataset repository as a ZIP archive."""

import io
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

URL = "https://github.com/LuchoBazz/ielts-ai-dataset/archive/refs/heads/main.zip"
TARGET = Path("dataset")

FOLDERS = ("practice-drills", "synthetic-official-mocks")


def main() -> None:
    request = urllib.request.Request(
        URL,
        headers={"User-Agent": "english-exam-bot"},
    )

    with urllib.request.urlopen(request, timeout=60) as response:
        archive = response.read()

    TARGET.mkdir(parents=True, exist_ok=True)
    downloaded = 0

    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        for name in zipped.namelist():
            parts = PurePosixPath(name).parts

            if not parts or ".." in parts or name.endswith("/"):
                continue

            folder_index = next(
                (i for i, part in enumerate(parts) if part in FOLDERS),
                None,
            )

            if folder_index is None:
                continue

            relative = Path(*parts[folder_index:])
            destination = TARGET / relative

            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(zipped.read(name))
            downloaded += 1

    print(f"Сохранено файлов: {downloaded}")
    print(f"Датасет загружен в: {TARGET.resolve()}")

    if downloaded == 0:
        raise RuntimeError("Не найдено ни одного файла IELTS в архиве.")


if __name__ == "__main__":
    main()
