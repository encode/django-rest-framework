"""
Handling of media types, as found in HTTP Content-Type and Accept headers.

See https://www.w3.org/Protocols/rfc2616/rfc2616-sec3.html#sec3.7
"""
import re

from django.utils.http import parse_header_parameters

_Q_ZERO_RE = re.compile(r'0(?:\.0{0,3})?')


def media_type_matches(lhs, rhs):
    """
    Returns ``True`` if the media type in the first argument <= the
    media type in the second argument.  The media types are strings
    as described by the HTTP spec.

    Valid media type strings include:

    'application/json; indent=4'
    'application/json'
    'text/*'
    '*/*'
    """
    lhs = _MediaType(lhs)
    rhs = _MediaType(rhs)
    return lhs.match(rhs)


def order_parsed_by_precedence(media_types):
    """
    Given an iterable of parsed ``_MediaType``, return a list of sets,
    ordered by precedence. Precedence is determined by how specific a media type is:

    3. 'type/subtype; param=val'
    2. 'type/subtype'
    1. 'type/*'
    0. '*/*'

    ``_MediaType`` is hashable by its original string, preserving the set-based dedup.
    """
    ret = [set(), set(), set(), set()]
    for media_type in media_types:
        ret[3 - media_type.precedence].add(media_type)
    return [bucket for bucket in ret if bucket]


def order_by_precedence(media_type_lst):
    """
    Returns a list of sets of media type strings, ordered by precedence.
    Precedence is determined by how specific a media type is:

    3. 'type/subtype; param=val'
    2. 'type/subtype'
    1. 'type/*'
    0. '*/*'
    """
    ret = [set(), set(), set(), set()]
    for media_type in media_type_lst:
        precedence = _MediaType(media_type).precedence
        ret[3 - precedence].add(media_type)
    return [media_types for media_types in ret if media_types]


class _MediaType:
    def __init__(self, media_type_str):
        self.orig = '' if (media_type_str is None) else media_type_str
        try:
            self.full_type, self.params = parse_header_parameters(self.orig)
        except ValueError:
            # Django raises ValueError above MAX_HEADER_LENGTH; degrade to a
            # media type that matches nothing rather than surfacing a 500.
            self.full_type, self.params = '', {}
        self.main_type, sep, self.sub_type = self.full_type.partition('/')

    def __eq__(self, other):
        return isinstance(other, _MediaType) and self.orig == other.orig

    def __hash__(self):
        return hash(self.orig)

    def _matches_parts(self, main_type, sub_type, params):
        for key in self.params:
            if key != 'q' and params.get(key, None) != self.params.get(key, None):
                return False

        if self.sub_type != '*' and sub_type != '*' and sub_type != self.sub_type:
            return False

        if self.main_type != '*' and main_type != '*' and main_type != self.main_type:
            return False

        return True

    def match(self, other):
        """Return true if this MediaType satisfies the given MediaType."""
        return self._matches_parts(other.main_type, other.sub_type, other.params)

    @property
    def precedence(self):
        """
        Return a precedence level from 0-3 for the media type given how specific it is.
        """
        if self.main_type == '*':
            return 0
        elif self.sub_type == '*':
            return 1
        elif not self.params or list(self.params) == ['q']:
            return 2
        return 3

    @property
    def _specificity(self):
        param_count = len(self.params) - (1 if 'q' in self.params else 0)
        return (self.precedence, param_count)

    @property
    def is_acceptable(self):
        """
        Return ``False`` if a valid RFC 9110 ``q=0`` quality value is present.
        Malformed or out-of-range ``q`` values are ignored.
        """
        q = self.params.get('q')
        return q is None or _Q_ZERO_RE.fullmatch(q) is None

    def __str__(self):
        ret = "%s/%s" % (self.main_type, self.sub_type)
        for key, val in self.params.items():
            ret += "; %s=%s" % (key, val)
        return ret
