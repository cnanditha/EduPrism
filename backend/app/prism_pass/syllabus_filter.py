"""Step 5: syllabus filter. A chunk is out of syllabus (grey) when it teaches concepts and either none of them is in the
syllabus, or its main (best-matching) concept is not. (The design doc only has the first rule; the second catches a
paragraph on an out-of-syllabus idea that merely uses an in-syllabus one, such as decay chains using the decay law.)
A chunk that teaches nothing specific (title, set-up text) stays neutral and in-scope."""


def in_syllabus(taught_keys: list[str], out_of_scope: set) -> bool:
    if not taught_keys:
        return True
    if taught_keys[0] in out_of_scope:
        return False
    return any(k not in out_of_scope for k in taught_keys)
