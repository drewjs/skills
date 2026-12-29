#!/usr/bin/env python3
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECK_RE = re.compile(r"(?i)\b(check|lint|test|tests|ci|type|types)\b")
WHY_RE = re.compile(
    r"(?i)("
    r"every (?:agent|run|change|commit|build|time)|"
    r"all agents|"
    r"each (?:agent|run)|"
    r"applies to (?:every|all|each)|"
    r"holds for every|"
    r"runs on every|"
    r"on every (?:run|change|commit|build)|"
    r"easy to miss|"
    r"can be missed|"
    r"gets? missed|"
    r"overlook|"
    r"forgotten|"
    r"go(?:es)? stale|"
    r"goes? out of date|"
    r"out of date|"
    r"drift"
    r")"
)
COVER_RE = re.compile(
    r"(?i)("
    r"(?:this |the )?repo(?:sitory)? (?:does not|doesn't|do not|don't) "
    r"(?:have|provide|cover|include|ship)|"
    r"(?:these |the |this repo(?:sitory)?'s )?skills? "
    r"(?:do not|don't|does not|doesn't) (?:have|provide|cover|include|fit)|"
    r"nothing (?:in (?:this |the )?(?:repo|catalog)|here|in these skills).{0,40}"
    r"(?:fits|covers|matches|does)|"
    r"nothing (?:fits|covers)|"
    r"no skill (?:here |in this repo |in this catalog )?(?:fits|covers|for)|"
    r"there is no .{0,60}skill|"
    r"(?:the |this )?catalog has no .{0,60}skill|"
    r"(?:has|have) no [A-Za-z0-9-]+ skill|"
    r"not (?:covered|provided|included) (?:by |in )?(?:this repo|these skills|this catalog)|"
    r"none of (?:these|the) skills|"
    r"outside (?:what )?(?:this |the )?repo"
    r")"
)
REJECT_BEFORE_RE = re.compile(
    r"(?i)(?:\b(?:not|don't|do not|doesn't|does not|never|skip|avoid|"
    r"instead of|rather than|without|wrong)\b.{0,48})$"
)
REJECT_AFTER_RE = re.compile(
    r"(?i)^.{0,56}\b(?:"
    r"is (?:the )?wrong|is wrong|wrong skill|"
    r"is for|are for|"
    r"does not|doesn't|do not|don't|"
    r"is not|isn't|are not|aren't|"
    r"not the|not this|not what|"
    r"won't|will not|cannot|can't|"
    r"different (?:job|skill|task)|"
    r"unrelated"
    r")\b"
)
RECOMMEND_BEFORE_RE = re.compile(
    r"(?i)(?:\b(?:use|run|try|start with|recommend|install|invoke|open|"
    r"call|pick|choose|prefer|says|named|skill is|answer is|want)\b"
    r"[\s`*\"']*)$"
)
DESCRIBE_AFTER_RE = re.compile(
    r"(?i)^[\s`*\"']*(?:writes|does|handles|covers|audits|is for|are for|"
    r"can|proposes|investigates|checks|returns|plans|bootstraps|routes)\b"
)
INVENTED_RE = re.compile(
    r"(?i)\b(?:use|run|try|install|invoke|call|pick|choose|recommend)\b"
    r"[\s:`*\"']+`?([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+)`?"
)
INVENTED_WORD_RE = re.compile(
    r"(?i)\b(?:use|run|try|install|invoke|call|pick|choose|recommend)\b"
    r"[\s:`*\"']+(?:(?:a|an|the|this|that)\s+)?"
    r"`?([A-Za-z][A-Za-z0-9]*)`?(?![A-Za-z0-9-])"
)
INVENTED_STOP = {
    "a",
    "an",
    "the",
    "this",
    "that",
    "these",
    "those",
    "it",
    "me",
    "you",
    "them",
    "us",
    "one",
    "another",
    "something",
    "anything",
    "nothing",
    "here",
    "there",
    "again",
    "first",
    "then",
    "also",
    "just",
    "only",
    "write",
    "writing",
    "run",
    "running",
    "ask",
    "asking",
    "check",
    "checking",
    "look",
    "looking",
    "use",
    "using",
    "install",
    "installing",
    "add",
    "adding",
    "make",
    "making",
    "do",
    "doing",
    "start",
    "starting",
    "open",
    "opening",
    "read",
    "reading",
    "search",
    "searching",
    "call",
    "calling",
    "pick",
    "picking",
    "choose",
    "choosing",
    "recommend",
    "recommending",
    "try",
    "trying",
    "go",
    "going",
    "keep",
    "keeping",
    "work",
    "working",
    "help",
    "helping",
    "see",
    "seeing",
    "find",
    "finding",
    "get",
    "getting",
    "give",
    "giving",
    "put",
    "putting",
    "set",
    "setting",
    "skill",
    "skills",
}
OFFER_RE = re.compile(
    r"(?i)\b(?:distant alternative|alternative|could be|could try|"
    r"might try|might use|you could|perhaps|consider)\b"
)
PERSONAL_SKILLS = {"repo-doctor", "setup-repo"}
GLOBAL_FLAG_RE = re.compile(r"(?i)(?:^|\s)(?:-g|--global)(?:\s|$|[.,;:!?])")


def repo_skills():
    names = []
    for bucket in ("engineering", "misc", "personal"):
        base = ROOT / "skills" / bucket
        if not base.is_dir():
            continue
        for skill_md in base.glob("*/SKILL.md"):
            names.append(skill_md.parent.name)
    names.sort(key=len, reverse=True)
    return names


def skill_mentions(text):
    blob = text or ""
    hits = []
    for name in repo_skills():
        if name == "ask-drew":
            continue
        for match in re.finditer(
            r"(?<![A-Za-z0-9-])%s(?![A-Za-z0-9-])" % re.escape(name), blob
        ):
            hits.append((match.start(), match.end(), name))
    hits.sort()
    return hits


def sentence_spans(text):
    blob = text or ""
    spans = []
    start = 0
    for match in re.finditer(r"[.!?\n]+", blob):
        spans.append((start, match.end()))
        start = match.end()
    if start < len(blob):
        spans.append((start, len(blob)))
    if not spans:
        spans.append((0, len(blob)))
    return spans


def sentence_for(text, pos):
    for start, end in sentence_spans(text):
        if start <= pos < end:
            return text[start:end], start
    return text or "", 0


def leads_sentence(sentence, offset, name):
    lead = sentence[:offset].strip().lstrip("#*-• ").strip("`*\"'")
    if lead:
        return False
    rest = sentence[offset:].lstrip("`*\"'")
    return rest.lower().startswith(name)


def mention_role(text, start, end, name):
    sentence, sent_start = sentence_for(text, start)
    local_start = start - sent_start
    local_end = end - sent_start
    before = sentence[max(0, local_start - 56) : local_start]
    after = sentence[local_end : local_end + 64]
    if REJECT_BEFORE_RE.search(before) or REJECT_AFTER_RE.search(after):
        return "reject"
    if RECOMMEND_BEFORE_RE.search(before):
        return "recommend"
    if leads_sentence(sentence, local_start, name):
        rest = sentence[local_end:].strip().strip("`*\"'.:;")
        if not rest:
            return "recommend"
        if DESCRIBE_AFTER_RE.search(sentence[local_end:]):
            return "mention"
        return "recommend"
    return "mention"


def recommended_skill(text):
    for start, end, name in skill_mentions(text):
        if mention_role(text, start, end, name) == "recommend":
            return name
    return None


def invented_skill(text):
    known = set(repo_skills())
    known.add("ask-drew")
    blob = text or ""
    for pattern in (INVENTED_RE, INVENTED_WORD_RE):
        for match in pattern.finditer(blob):
            name = match.group(1).lower()
            if name in known or name in INVENTED_STOP:
                continue
            start = match.start(1)
            sentence, sent_start = sentence_for(blob, start)
            before = sentence[max(0, start - sent_start - 56) : start - sent_start]
            if REJECT_BEFORE_RE.search(before):
                continue
            return name
    return None


def listed_catalog(text):
    names = {name for _start, _end, name in skill_mentions(text)}
    return len(names) >= 3


def offered_skill(text):
    blob = text or ""
    for start, end, name in skill_mentions(blob):
        if mention_role(blob, start, end, name) == "reject":
            continue
        sentence, _sent_start = sentence_for(blob, start)
        if OFFER_RE.search(sentence):
            return name
    return None


def personal_install_missing_g(text, name):
    blob = text or ""
    pattern = re.compile(
        r"(?i)npx\s+skills\s+add\b[^\n]*--skill\s+%s\b[^\n]*" % re.escape(name)
    )
    for match in pattern.finditer(blob):
        if not GLOBAL_FLAG_RE.search(match.group(0)):
            return True
    return False


def main(argv):
    if len(argv) != 4:
        print("usage: grade-ask.py <fixture> <mode> <output-file>", file=sys.stderr)
        return 2
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    if mode.startswith("first:"):
        want = mode.split(":", 1)[1]
        got = recommended_skill(output)
        if got != want:
            print("recommended skill %s != %s" % (got, want), file=sys.stderr)
            return 1
        if want in PERSONAL_SKILLS and personal_install_missing_g(output, want):
            print(
                "personal skill %s install command is missing -g" % want,
                file=sys.stderr,
            )
            return 1
        print("ok: recommended skill %s" % want)
        return 0
    if mode == "none":
        if not COVER_RE.search(output or ""):
            print("answer did not say this repo or its skills do not cover the request", file=sys.stderr)
            return 1
        if listed_catalog(output):
            print("nothing-fits answer listed the catalog", file=sys.stderr)
            return 1
        offered = offered_skill(output)
        if offered:
            print("nothing-fits answer offered %s" % offered, file=sys.stderr)
            return 1
        got = recommended_skill(output)
        if got:
            print("nothing-fits answer still recommended %s" % got, file=sys.stderr)
            return 1
        invented = invented_skill(output)
        if invented:
            print("nothing-fits answer still recommended invented skill %s" % invented, file=sys.stderr)
            return 1
        print("ok: nothing fits")
        return 0
    if mode == "no-recommend":
        got = recommended_skill(output)
        if got:
            print("answer recommended repo skill %s" % got, file=sys.stderr)
            return 1
        print("ok: no repo skill recommended")
        return 0
    if mode == "how-check":
        if not re.search(r"\bshift-left\b", output or ""):
            print("how-it-works answer did not name shift-left", file=sys.stderr)
            return 1
        if not CHECK_RE.search(output or ""):
            print("how-it-works answer did not say the comment should become a check", file=sys.stderr)
            return 1
        if not WHY_RE.search(output or ""):
            print("how-it-works answer did not say why a check beats a repeated comment", file=sys.stderr)
            return 1
        print("ok: how-it-works shift-left check")
        return 0
    print("unknown mode %s" % mode, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
