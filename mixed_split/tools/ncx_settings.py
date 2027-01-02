"""The names of the mixed split's settings in the environment (Mistral 5 Nano), and what the builds up to `awake` call them.

Decided by the Human User on 2026-12-31: the word of the ./mistral5-nano option where there is one, what the value means, the unit at the end."""
import mmap

FORMER = {  # former name: name
    "NCX_SPLIT_AHEAD": "NCX_OVERLAP_PREFILL",
    "NCX_SPLIT_WRITE_AHEAD": "NCX_OVERLAP_MTP",
    "NCX_WRITE_AHEAD_MIN": "NCX_OVERLAP_MTP_MIN_CHANCE",
    "NCX_OVERLAP_DRAFTS": "NCX_OVERLAP_MTP_DRAFTS",
    "NCX_IDX_MMA": "NCX_KEY_SEARCH",  # 0 or a number; now `old` or `new`
    "NCX_KEEP_AWAKE_MS": "NCX_KEEP_GPU_AWAKE_EVERY_MS",
    "NCX_DRAFT_GIB": "NCX_DRAFTER_MIN_FREE_GIB",
    "NCX_PICTURE_GIB": "NCX_VISION_MIN_FREE_GIB",
    "NCX_DRAFT_TIMEOUT_MS": "NCX_DRAFTER_TIMEOUT_MS",
    "NCX_PICTURE_LIMIT_S": "NCX_VISION_TIMEOUT_S",
    "NCX_FRONT_TIMEOUT_MS": "NCX_WORKER_TIMEOUT_MS",
    "NCX_SPLIT_TIME": "NCX_STAGE_TIMES",
    "NCX_SPLIT_TRACE": "NCX_TRACE_DIR",
    "NCX_SOFT_EXIT": "NCX_PROFILER_EXIT",
    "NCX_IDENT_SIZES": "NCX_COMPARE_WINDOWS",
    "NCX_IDENT_GRAPHS": "NCX_COMPARE_GRAPHS",
    "NCX_SPLIT_TEST_REFUSE": "NCX_TEST_WORKER_REFUSE_STEP",
    "NCX_SPLIT_TEST_SLOW": "NCX_TEST_SLOW_PREFILL_MS",
    "NCX_SPLIT_TEST_SLOW_WINDOW": "NCX_TEST_SLOW_WINDOW_MS",
    "NCX_SPLIT_TEST_GUESS": "NCX_TEST_WRONG_GUESS_EVERY",
    "NCX_SPLIT_TEST_NO_COPY": "NCX_TEST_NO_ROOM_ON_STAGE",
    "NCX_SPLIT_TEST_LOSE": "NCX_TEST_LOSE_CHECKPOINT",
    "NCX_SPLIT_TEST_LOSE_CHAT": "NCX_TEST_LOSE_CONVERSATION",
    "NCX_DRAFT_TEST_DIE": "NCX_TEST_DRAFTER_DIE",
    "NCX_DRAFT_TEST_HANG": "NCX_TEST_DRAFTER_HANG",
}
NEW = (  # since 2027-01-02, never had another name
    "NCX_CHECK_VALUES",  # 1: compare every copy of saved state and look for values that are not finite (diagnosis)
    "NCX_TEST_DAMAGE",  # tests: damage one value on purpose
)
TODAY = {new: old for old, new in FORMER.items()}
BY_OPTION = {"NCX_OVERLAP_PREFILL": "--overlap-prefill", "NCX_OVERLAP_MTP": "--overlap-mtp", "NCX_W2_COLSKIP": "--zero-skip"}  # ./mistral5-nano always sets these itself
GONE = ("NCX_IDX_MMA_AMD",)


def knows(exe: str, word: bytes) -> bool:
    """Does the program contain this word?"""
    with open(exe, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        return m.find(word) >= 0


def for_build(env: dict[str, str], exe: str) -> dict[str, str]:
    """`env`, given in the names of today, in the names this build reads."""
    if knows(exe, b"NCX_OVERLAP_PREFILL"):
        return dict(env)
    out = {}
    for name, value in env.items():
        if name == "NCX_KEY_SEARCH":  # `new` is what a build does by itself, if it has it
            if value == "old":
                out["NCX_IDX_MMA"] = "0"
            continue
        out[TODAY.get(name, name)] = value
    return out


def from_shell(shell: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """The NCX_ settings of the shell in the names of today, without the empty ones, and what there is to say about them."""
    out, say = {}, []
    for name in sorted((n for n in shell if n.startswith("NCX_")), key=lambda n: (n not in FORMER, n)):  # today's names last: they win
        value = shell[name].strip()
        if not value:
            say.append(f"{name} is empty in your shell and counts as not set")
            continue
        if name in GONE:
            say.append(f"{name} is gone and has no effect; NCX_KEY_SEARCH=old is for all cards")
            continue
        new = FORMER.get(name, name)
        if name == "NCX_IDX_MMA":
            value = "old" if value == "0" else "new"
        if new != name:
            say.append(f"{name} is called {new} now")
        if new in BY_OPTION:
            say.append(f"{new} from your shell is not used: {BY_OPTION[new]} decides")
            continue
        out[new] = value
    if out:
        say.append("from your shell: " + ", ".join(f"{k}={v}" for k, v in sorted(out.items())))
    return out, say
