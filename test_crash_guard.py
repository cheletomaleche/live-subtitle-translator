from crash_guard import install_crash_guard, sanitize, valid_api_key

key = "cd \"$env:USERPROFILE\\Desktop\\x\"\npy -m venv .venv"
msg = f"invalid x-goog-api-key header: {key}"
out = sanitize(msg, key)
assert "venv" not in out and "USERPROFILE" not in out, out
assert sanitize("Authorization: Bearer abcdef123456") == "Authorization: ***"
assert "AIza" not in sanitize("bad key AIzaSyD1234567890abcd")
assert "AQ.Abc" not in sanitize("bad express key AQ.Abc1234567890xyz")
assert not valid_api_key(key)
assert not valid_api_key("")
assert valid_api_key("AIzaSyD1234567890")
assert valid_api_key("AQ.Abc1234567890xyz")

captured = []
install_crash_guard(secrets=("AQ.SecretToken12345",), on_error=captured.append)
import sys
sys.excepthook(RuntimeError, RuntimeError("boom AQ.SecretToken12345"), None)
assert len(captured) == 1 and "SecretToken" not in captured[0] and "RuntimeError" in captured[0], captured
print("test_crash_guard ok")
