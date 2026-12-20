"""Owning runtime of the credential-free private review qualification."""

import importlib.metadata

import static_evaluator

PYTHON = '3.13.18'
RETAINED_LOCK = 'de37abd87a5603daf2d253ec450f200eab0530ae4b03c852cb2de32e7178142b'
RETAINED_SDK3_LOCK = '09f7411cde907ab8b7c2b0b377bc40f6fe3112320863d7d5525eb4e86d753f73'
RETAINED_SDK362_LOCK = '090db7db81448d64012b0b1f5225a7266417ebce01ac4c889877d8172b4e314d'
RETAINED_SDK363_LOCK = '579dbd5c3e666f34b64ad952e41587ef181a39073df8b8bd02a5c4c5badd2745'
LOCK = '3296f0106e97716b16e9df8f5cf769a8da86543b19987d5a5396918bbb30a478'
OPENAI_VERSION = '3.74.1'
PYDANTIC_VERSION = '2.14.4'
PINS = {'openai': OPENAI_VERSION, 'pydantic': PYDANTIC_VERSION, 'skillevaluator': static_evaluator.VERSION}
RETAINED_121 = 'review-121-v1'
RETAINED_SDK3_PROFILES = ('review-121-v2', 'review-121-v3')
RETAINED_SDK362 = 'review-121-v4'
RETAINED_140 = 'review-140-v1'
RETAINED_140_V2 = 'review-140-v2'
RETAINED_OVERLAY = {'openai': '2.54.0', 'pydantic': '2.14.3', 'certifi': '2026.10.23',
                    'pydantic-core': '2.50.4', 'typing-inspection': '0.4.5', 'httpx': '0.28.1'}
SDK362_OVERLAY = {**RETAINED_OVERLAY, 'openai': '3.62.2', 'pydantic': '2.14.4',
                  'pydantic-core': '2.50.5', 'httpx2': '2.16.2', 'httpcore2': '2.16.2'}
SDK363_OVERLAY = {
    **SDK362_OVERLAY, 'openai': '3.63.0', 'certifi': '2026.11.20', 'httpx': '0.29.0', 'httpx2': '2.17.2',
    'httpcore2': '2.17.2', 'idna': '3.21',
}
OVERLAY = {**SDK363_OVERLAY, **PINS, 'httpx2': '2.18.1', 'httpcore2': '2.18.1', 'idna': '3.22',
           'jiter': '0.20.1'}


def owner(profile):
    if profile in ('active', RETAINED_140, RETAINED_140_V2):
        return static_evaluator.VERSIONS
    if profile in (*RETAINED_SDK3_PROFILES, RETAINED_121, RETAINED_SDK362):
        return static_evaluator.RETAINED_121
    return static_evaluator.RETAINED


def validator_pins(profile='active'):
    if profile == 'active':
        pins = OVERLAY
    elif profile == RETAINED_140_V2:
        pins = SDK363_OVERLAY
    elif profile in (RETAINED_SDK362, RETAINED_140):
        pins = SDK362_OVERLAY
    elif profile in RETAINED_SDK3_PROFILES:
        pins = {**SDK362_OVERLAY, 'openai': '3.60.0'}
    else:
        pins = RETAINED_OVERLAY
    return {**pins, 'skillevaluator': owner(profile)['skillevaluator']}


def validate_install(profile='active'):
    static_evaluator.validate_install(python=PYTHON, owner=owner(profile))
    expected = validator_pins(profile)
    if {name: importlib.metadata.version(name) for name in expected} != expected:
        raise ValueError('Unexpected private review dependency overlay')
    try:
        importlib.metadata.version('harbor')
    except importlib.metadata.PackageNotFoundError:
        return
    raise ValueError('Private review environment must exclude Harbor')
