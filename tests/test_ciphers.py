import pytest

from src import caesar, rail_fence, vigenere


def test_caesar_known():
    assert caesar.encrypt("abc XYZ!", 3) == "def ABC!"
    assert caesar.decrypt("def", 3) == "abc"


def test_caesar_brute_force_contains_plaintext():
    assert caesar.brute_force(caesar.encrypt("hello", 7))[7] == "hello"


def test_caesar_rejects_non_int():
    with pytest.raises(ValueError):
        caesar.encrypt("a", "3")


def test_vigenere_known():
    assert vigenere.encrypt("attackatdawn", "lemon") == "lxfopvefrnhr"
    assert vigenere.decrypt("lxfopvefrnhr", "lemon") == "attackatdawn"


def test_vigenere_empty_key():
    with pytest.raises(ValueError):
        vigenere.encrypt("hi", "123")


def test_rail_known():
    assert rail_fence.encrypt_rail("WEAREDISCOVEREDFLEEATONCE", 3) == "WECRLTEERDSOEEFEAOCAIVDEN"


@pytest.mark.parametrize("text", ["hello*world", "a", "", "x" * 40])
@pytest.mark.parametrize("key", [1, 2, 5, 100])
def test_rail_round_trip(text, key):
    assert rail_fence.decrypt_rail(rail_fence.encrypt_rail(text, key), key) == text


@pytest.mark.parametrize("key", [0, -1, "2"])
def test_rail_bad_key(key):
    with pytest.raises(ValueError):
        rail_fence.encrypt_rail("abc", key)


# Non-ASCII letters (lecturer's HW1 feedback, 2026-11-24): "café" crashed Caesar and silently
# became "nern" in Vigenere, which never decrypted back. Only a-z and A-Z are shifted now.
NON_ASCII = ["café", "Crème Brûlée", "straße", "Ünïcödé", "გამარჯობა", "Kelvin K", "İstanbul"]


@pytest.mark.parametrize("text", NON_ASCII)
def test_caesar_round_trips_non_ascii(text):
    assert caesar.decrypt(caesar.encrypt(text, 3), 3) == text


@pytest.mark.parametrize("text", NON_ASCII)
def test_vigenere_round_trips_non_ascii(text):
    assert vigenere.decrypt(vigenere.encrypt(text, "lemon"), "lemon") == text


def test_non_ascii_letters_pass_through_unchanged():
    assert caesar.encrypt("café", 3) == "fdié"
    assert vigenere.encrypt("café", "lemon") == "neré"          # é keeps its place and uses no key letter
    assert vigenere.encrypt("éattackatdawn", "lemon") == "élxfopvefrnhr"


def test_vigenere_key_with_a_non_ascii_letter_is_an_error_not_a_wrong_shift():
    with pytest.raises(ValueError, match="a to z; remove é"):
        vigenere.encrypt("hi", "clé")
    assert vigenere.validate_key("Le Mon 42!") == "lemon"         # spaces, digits, punctuation: dropped as before


def test_cli_encrypts_cafe_without_an_error(capsys):
    from src import cli
    cli.main(["encrypt", "caesar", "café", "3"])
    assert capsys.readouterr().out.strip() == "fdié"
