from backend.frozen_env import bundled_browsers_dir, fix_playwright_path


def test_source_run_untouched():
    env = {"LOCALAPPDATA": "C:/Users/x/AppData/Local"}
    assert fix_playwright_path(env, frozen=False, meipass="") is None and "PLAYWRIGHT_BROWSERS_PATH" not in env


def test_frozen_hook_zero_points_to_user_folder(tmp_path):
    env = {"PLAYWRIGHT_BROWSERS_PATH": "0", "LOCALAPPDATA": str(tmp_path)}
    out = fix_playwright_path(env, frozen=True, meipass=str(tmp_path / "_internal"))
    assert out == str(tmp_path / "ms-playwright") == env["PLAYWRIGHT_BROWSERS_PATH"]


def test_frozen_keeps_bundled_browsers_and_user_choice(tmp_path):
    mp = tmp_path / "_internal"
    bundled_browsers_dir(str(mp)).mkdir(parents=True)
    env = {"PLAYWRIGHT_BROWSERS_PATH": "0", "LOCALAPPDATA": str(tmp_path)}
    assert fix_playwright_path(env, frozen=True, meipass=str(mp)) is None and env["PLAYWRIGHT_BROWSERS_PATH"] == "0"
    env2 = {"PLAYWRIGHT_BROWSERS_PATH": "D:/browsers", "LOCALAPPDATA": str(tmp_path)}
    assert fix_playwright_path(env2, frozen=True, meipass="") is None and env2["PLAYWRIGHT_BROWSERS_PATH"] == "D:/browsers"
