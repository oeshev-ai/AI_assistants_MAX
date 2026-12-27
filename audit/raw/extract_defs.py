import ast
from pathlib import Path

REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}
FILES = [
    "app/storage/topic_history.py",
    "app/llm/polza_media.py",
    "app/memory/file_storage.py",
    "app/infra/cost_tracker.py",
    "app/media/upload_server.py",
    "app/llm/image_ops.py",
    "app/llm/chat_runtime.py",
    "app/infra/settings.py",
    "app/storage/assistant_storage.py",
    "app/infra/rate_limiter.py",
    "app/infra/job_queue.py",
    "app/bot/runtime.py",
    "app/bot/photo_flow.py",
    "app/llm/media_api.py",
    "app/media/media_tools.py",
    "app/bot/main.py",
    "app/max/types.py",
    "app/vk/types.py",
    "app/llm/video_api.py",
]


def defs(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(node, ast.ClassDef) else "def"
            out.append(f"{kind} {node.name}")
    return out


def main() -> None:
    for repo, root in REPOS.items():
        print(f"===== {repo} =====")
        for rel in FILES:
            path = root / rel
            if not path.exists():
                continue
            loc = path.read_text(encoding="utf-8").count("\n") + 1
            print(f"--- {rel} loc={loc} ---")
            for item in defs(path):
                print(" ", item)


if __name__ == "__main__":
    main()
