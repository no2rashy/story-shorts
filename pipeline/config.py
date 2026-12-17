from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None):
    cfg = yaml.safe_load((Path(path) if path else ROOT / "config.yaml").read_text())
    cfg["styles"] = {p.stem: yaml.safe_load(p.read_text()) for p in sorted((ROOT / "styles").glob("*.yaml"))}
    cfg["style_def"] = cfg["styles"][cfg["style"]]
    return cfg
