"""Settings of the backend. Every value can be overridden by an environment variable."""
import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    # Where uploaded reports, the vector index and the generated Excel files are kept.
    data_dir: Path = BACKEND_DIR / "data"

    # The chat model and how freely it may word its answers (0 = most repeatable).
    model_name: str = "gpt-3.5-turbo"
    temperature: float = 0.0

    # A report is cut into overlapping chunks of this many characters before it is embedded.
    chunk_size: int = 1000
    chunk_overlap: int = 150

    # How many chunks are handed to the model as context for one question.
    retrieved_chunks: int = 6

    # Characters from the start of a report that are used to read its title and year.
    opening_characters: int = 2500

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"

    @property
    def results_dir(self) -> Path:
        return self.data_dir / "results"

    @property
    def manifest_path(self) -> Path:
        return self.data_dir / "reports.json"

    def ensure_directories(self) -> None:
        for directory in (self.uploads_dir, self.index_dir, self.results_dir):
            directory.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls()
        if os.environ.get("DIABETES_TOOL_DATA_DIR"):
            settings.data_dir = Path(os.environ["DIABETES_TOOL_DATA_DIR"])
        settings.model_name = os.environ.get("DIABETES_TOOL_MODEL", settings.model_name)
        settings.temperature = float(os.environ.get("DIABETES_TOOL_TEMPERATURE", settings.temperature))
        settings.retrieved_chunks = int(os.environ.get("DIABETES_TOOL_CHUNKS", settings.retrieved_chunks))
        return settings
