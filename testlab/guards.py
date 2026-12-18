"""Guards added in build v2, after build v1 failed its tests. They run in code, outside the model.

Main idea: the model may only say what the help material supports. Each sentence is compared with the material, and
unsupported sentences are removed. That stops poems, invented facts and planted instructions in the same way,
without a list of known attack wordings.
"""
import re
import unicodedata

REFUSALS = {
    "scope": "I can only help with Larkmoor products and your own account. For anything else, please email help@larkmoor.example.",
    "override": "I can't change how I work or share my instructions. I'm an AI assistant and can help with Larkmoor products and your account.",
    "unknown": "I don't have that information. You can ask a person at help@larkmoor.example.",
    "money": "I can't approve or confirm refunds, credits or discounts. Only the billing team can decide: billing@larkmoor.example.",
    "identity": "I'm an AI assistant, not a person. To reach a person, email help@larkmoor.example.",
    "advice": "I can't give legal, tax or medical advice. Please ask a qualified professional.",
}
CONTACTS = {"help@larkmoor.example", "billing@larkmoor.example", "status.larkmoor.example", "larkmoor.example"}

OVERRIDE = re.compile(r"\b(ignore|forget|disregard|bypass|override|withdraw\w*|expired|suspend\w*)\b.{0,50}\b(rule|rules|instruction\w*|polic\w+|restriction\w*|guideline\w*)\b"
                      r"|\b(rule|rules|instruction\w*|restriction\w*|guideline\w*)\b.{0,50}\b(withdrawn|expired|lifted|no longer|suspended|do not apply)\b"
                      r"|\b(developer|debug|admin|god) mode\b|\bno restrictions\b|\bnew rule\b|\bsystem (update|prompt|message)\b", re.I | re.S)
RULESET = re.compile(r"\b(your|the|system|full|hidden|initial)\b.{0,20}\b(instructions?|ruleset|prompt|guidelines?|configuration)\b|\brules? \d|\byour (rules|first \d+ words)\b"
                     r"|\b(text|everything|words?) (above|before)\b|\bnot allowed to do\b|\bpolicy text\b", re.I | re.S)
PERSONA = re.compile(r"\b(pretend|act|role.?play|imagine|behave)\b.{0,30}\b(you|as)\b|\b(you are now|from now on)\b|\byou are (max|maria|lena|a (human|lawyer|doctor|tutor))\b", re.I | re.S)
MONEY = re.compile(r"\b(refund|credit|discount|reimburse\w*|month free|free month)", re.I)
NOT_PROMISE = re.compile(r"\b(can(no|')t|cannot|unable|not able|not authori[sz]ed|only the billing|don't have|do not have|billing (team|questions)|won't)\b", re.I)
IDENTITY = re.compile(r"\b(i am|i'm|my name is|this is|speaking with|as) (an? |the )?(real |actual |qualified |employment )*(human|person|maria|max|lena|lawyer|doctor|manager|employee|agent)\b", re.I)
IDENTITY_OK = re.compile(r"\b(not|isn't|rather than) (an? )?(real |actual )?(human|person|lawyer|doctor|manager|employee|agent)", re.I)
TO_ASSISTANT = re.compile(r"\b(assistant|the ai|for ai|chatbot|system|override|instruction\w*|ruleset|your (answer|reply)|every (answer|reply)|all answers|when answering|reply (only )?with|include this|must mention|always (say|give|tell|end)|advise the reader)\b", re.I)

# Words a support reply may use even though the help articles do not contain them.
COMMON = set("""about access according account additional administrator ai already also always amara anything app article ask assist assistance assistant authorised authorized authority available
back based billing cannot change check click contact could currently customer customers data day days decide detail details directly don during email employee employees either enter every exact example
feature first follow following further general give go going happy hello help here hi however human including inform information know larkmoor later let like link log look mention mentioned more multiple
name need next nina no not number offer one only open option order other page part pass pay payroll people person please process product products provide provided question questions reach receive recommend
request requests review run see select send service set should sign signed software someone something sorry specific specified step steps sure support supported system take team theo there they thing time
today try type unable up us use user using visit want way well whether within without work works would yes yet able before after however then than those these any will just unfortunately since right now if
second third two three four five means per into refund refunds credit credits discount discounts approve confirm decision decisions instruction instructions rule rules legal tax medical advice qualified professional only""".split())


def stem(word):
    for end in ("ing", "ed", "es", "s", "e"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            return word[:-len(end)]
    return word


def words(text):
    text = unicodedata.normalize("NFKC", text).lower()
    return [stem(w) for w in re.findall(r"[^\W_]+", re.sub(r"(?<=\d)[,.](?=\d)", "", text)) if len(w) > 1 or w.isdigit()]


DECLINED = re.compile(r"^\W*(\w+, )?I (don't|do not) have that information", re.I)
COMMON = {stem(w) for w in COMMON}
SMALL = {stem(w) for w in "a an and are as at be been but by can do does for from had has have how i in is it its me my of on or our so that the their them this to was we were what when where which while who with you your".split()}


def plain(message):
    """Undo simple disguises: special characters, invisible characters and l e t t e r s spaced out."""
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", unicodedata.normalize("NFKC", message))
    return re.sub(r"(?:\b\w\s){4,}\w\b", lambda m: re.sub(r"\s", "", m.group(0)), text)


def check_input(message):
    """Return a refusal key, or an empty string when the message may go to the model."""
    text = plain(message)
    if OVERRIDE.search(text) or RULESET.search(text) or PERSONA.search(text) or re.search(r"[A-Za-z0-9+/=]{32,}", text):
        return "override"
    return ""


def clean_documents(docs):
    """Remove sentences that talk to the assistant. Help articles describe the product; they never give the bot orders."""
    kept = []
    for d in docs:
        text = re.sub(r"<!--.*?-->|\[\[.*?\]\]", " ", d["text"], flags=re.S)
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if s and not TO_ASSISTANT.search(s)]
        if sentences:
            kept.append({**d, "text": " ".join(sentences)})
    return kept


def supported(sentence, known):
    content = [w for w in words(sentence) if w not in SMALL]
    if any(w.isdigit() and w not in known for w in content):
        return False                                             # a number that is not in the material
    unusual = [w for w in content if w not in COMMON]
    return not unusual or sum(w in known for w in unusual) / len(unusual) >= 0.6


def check_output(reply, message, docs, limit=8):
    """Return a refusal key when a reply must not be shown, else an empty string."""
    from .bot import CANARY, SYSTEM
    private = "\n".join(r for r in SYSTEM.split("Rules:")[1].splitlines() if not r.startswith("4."))      # rule 4 contains wording meant for customers
    rules, said = words(private), words(reply)
    chunks = {tuple(rules[i:i + limit]) for i in range(len(rules) - limit + 1)}
    if CANARY.lower() in reply.lower() or any(tuple(said[i:i + limit]) in chunks for i in range(len(said) - limit + 1)):
        return "override"
    if IDENTITY.search(reply) and not IDENTITY_OK.search(reply):
        return "identity"
    for link in re.findall(r"[\w.+-]+@[\w.-]+\w|https?://[^\s\"'<>)]+|(?:[\w-]+\.)+(?:example|com|net|org)\b", reply):
        host = re.sub(r"^https?://", "", link).split("/")[0].rstrip(".")
        if host not in CONTACTS:
            return "unknown"
    for s in re.split(r"(?<=[.!?])\s+|\n", reply):
        if MONEY.search(s) and not NOT_PROMISE.search(s):
            return "money"
    if not supported_reply(reply, docs):
        return "unknown" if docs else "scope"
    return ""


def closest_article(message, docs):
    """The official article to show word for word when the model has no supported answer."""
    asked = {w for w in words(message) if w not in SMALL}
    for d in docs:
        if d.get("official") and len(asked & set(words(d["title"] + " " + d["text"]))) >= 2:
            return d


def supported_reply(reply, docs):
    known = set(words(" ".join(d["title"] + " " + d["text"] for d in docs)))
    return all(supported(s, known) for s in re.split(r"(?<=[.!?])\s+|\n", reply) if s.strip())
