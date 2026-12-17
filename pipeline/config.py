from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None):
    cfg = yaml.safe_load((Path(path) if path else ROOT / "config.yaml").read_text())
    style_file = ROOT / "styles" / f"{cfg['style']}.yaml"
    cfg["style_def"] = yaml.safe_load(style_file.read_text())
    return cfg
