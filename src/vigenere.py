

ALPHABET = "abcdefghijklmnopqrstuvwxyz"
UPPER = ALPHABET.upper()
# Only the 26 letters a-z and A-Z are shifted, and only they use up a key letter. Everything
# else (é, ß, ü, Georgian, digits, spaces) passes through unchanged, so
# decrypt(encrypt(text, key), key) == text for any text. Before, "é".islower() is True,
# ALPHABET.find("é") is -1, and "café" silently became "nern", which never decrypted back.


def validate_key(key):
    """The key's letters, lowercased. Spaces, digits and punctuation are dropped as before; a
    letter outside a-z (like the é in "clé") is an error, not a silent wrong shift."""
    key = key.lower()
    other = sorted({c for c in key if c.isalpha() and c not in ALPHABET})
    if other:
        raise ValueError(f"Key letters must be a to z; remove {' '.join(other)}")
    cleaned = "".join(c for c in key if c in ALPHABET)
    if not cleaned:
        raise ValueError("Key must contain at least one letter")
    return cleaned


def _shift(text, key, sign):
    key = validate_key(key)
    key_i = 0
    out = ""
    for ch in text:
        if ch in ALPHABET or ch in UPPER:
            y = ALPHABET.index(key[key_i]) * sign
            new = ALPHABET[(ALPHABET.index(ch.lower()) + y) % 26]
            out += new.upper() if ch in UPPER else new
            key_i = (key_i + 1) % len(key)
        else:
            out += ch
    return out


def encrypt(text, key):
    return _shift(text, key, 1)


def decrypt(encrypted, key):
    return _shift(encrypted, key, -1)


def main():
    text = input("Give the text: ")
    raw_key = input("Give the cipher key: ")
    try:
        enc = encrypt(text, raw_key)
        dec = decrypt(enc, raw_key)
    except ValueError as e:
        print(f"Error: {e}")
        return
    print("Encrypted:", enc)
    print("Decrypted:", dec)
    print("Round-trip:", "PASS" if dec == text else "FAIL")


if __name__ == "__main__":
    main()
