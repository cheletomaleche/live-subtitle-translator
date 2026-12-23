from crash_guard import sanitize, valid_api_key

key = "cd \"$env:USERPROFILE\\Desktop\\x\"\npy -m venv .venv"
msg = f"invalid x-goog-api-key header: {key}"
out = sanitize(msg, key)
assert "venv" not in out and "USERPROFILE" not in out, out
assert sanitize("Authorization: Bearer abcdef123456") == "Authorization: ***"
assert "AIza" not in sanitize("bad key AIzaSyD1234567890abcd")
assert not valid_api_key(key)
assert not valid_api_key("")
assert valid_api_key("AIzaSyD1234567890")
print("test_crash_guard ok")
