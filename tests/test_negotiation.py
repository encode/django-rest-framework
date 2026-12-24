from unittest import mock

import pytest
from django.http import Http404
from django.test import TestCase

from rest_framework import exceptions
from rest_framework.negotiation import (
    BaseContentNegotiation, DefaultContentNegotiation
)
from rest_framework.renderers import BaseRenderer
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from rest_framework.utils import mediatypes
from rest_framework.utils.mediatypes import (
    _MediaType, order_parsed_by_precedence
)

factory = APIRequestFactory()


class MockOpenAPIRenderer(BaseRenderer):
    media_type = 'application/openapi+json;version=2.0'
    format = 'swagger'


class MockJSONRenderer(BaseRenderer):
    media_type = 'application/json'


class MockHTMLRenderer(BaseRenderer):
    media_type = 'text/html'


class NoCharsetSpecifiedRenderer(BaseRenderer):
    media_type = 'my/media'


class TestAcceptedMediaType(TestCase):
    def setUp(self):
        self.renderers = [MockJSONRenderer(), MockHTMLRenderer(), MockOpenAPIRenderer()]
        self.negotiator = DefaultContentNegotiation()

    def select_renderer(self, request):
        return self.negotiator.select_renderer(request, self.renderers)

    def test_client_without_accept_use_renderer(self):
        request = Request(factory.get('/'))
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_media_type == 'application/json'

    def test_client_underspecifies_accept_use_renderer(self):
        request = Request(factory.get('/', HTTP_ACCEPT='*/*'))
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_media_type == 'application/json'

    def test_client_overspecifies_accept_use_client(self):
        request = Request(factory.get('/', HTTP_ACCEPT='application/json; indent=8'))
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_media_type == 'application/json; indent=8'

    def test_client_specifies_parameter(self):
        request = Request(factory.get('/', HTTP_ACCEPT='application/openapi+json;version=2.0'))
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_media_type == 'application/openapi+json;version=2.0'
        assert accepted_renderer.format == 'swagger'

    def test_match_is_false_if_main_types_not_match(self):
        mediatype = _MediaType('test_1')
        another_mediatype = _MediaType('test_2')
        assert mediatype.match(another_mediatype) is False

    def test_mediatype_match_is_false_if_keys_not_match(self):
        mediatype = _MediaType(';test_param=foo')
        another_mediatype = _MediaType(';test_param=bar')
        assert mediatype.match(another_mediatype) is False

    def test_mediatype_precedence_with_wildcard_subtype(self):
        mediatype = _MediaType('test/*')
        assert mediatype.precedence == 1

    def test_mediatype_string_representation(self):
        mediatype = _MediaType('test/*; foo=bar')
        assert str(mediatype) == 'test/*; foo=bar'

    def test_raise_error_if_no_suitable_renderers_found(self):
        class MockRenderer:
            format = 'xml'
        renderers = [MockRenderer()]
        with pytest.raises(Http404):
            self.negotiator.filter_renderers(renderers, format='json')

    def test_accept_header_length_limit(self):
        prefix = 'text/plain,'
        limit = self.negotiator.max_accept_header_length
        header = prefix + ' ' * (limit - len(prefix) - len('application/json')) + 'application/json'
        request = Request(factory.get('/', HTTP_ACCEPT=header))
        assert self.negotiator.get_accept_list(request) == ['text/plain', 'application/json']

        request = Request(factory.get('/', HTTP_ACCEPT=header + 'x'))
        assert self.negotiator.get_accept_list(request) == ['text/plain']

    def test_accept_header_without_separator(self):
        header = 'x' * (self.negotiator.max_accept_header_length + 1)
        request = Request(factory.get('/', HTTP_ACCEPT=header))
        assert self.negotiator.get_accept_list(request) == []
        with pytest.raises(exceptions.NotAcceptable):
            self.select_renderer(request)

    def test_accept_token_length_limit(self):
        prefix = 'application/json; padding='
        token = prefix + 'x' * (self.negotiator.max_media_type_length - len(prefix))
        request = Request(factory.get('/', HTTP_ACCEPT=token))
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_renderer is self.renderers[0]
        assert accepted_media_type == token

        request = Request(factory.get('/', HTTP_ACCEPT=token + 'x, text/html'))
        assert self.negotiator.get_accept_list(request) == ['text/html']
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_renderer is self.renderers[1]
        assert accepted_media_type == 'text/html'

    def test_accept_token_count_limit(self):
        tokens = ['text/x%d' % i for i in range(self.negotiator.max_accept_tokens - 1)]
        request = Request(factory.get('/', HTTP_ACCEPT=', '.join(tokens + ['application/json'])))
        accepted_renderer, accepted_media_type = self.select_renderer(request)
        assert accepted_renderer is self.renderers[0]
        assert accepted_media_type == 'application/json'

        request = Request(factory.get('/', HTTP_ACCEPT=', '.join(tokens + ['text/plain', 'application/json'])))
        with pytest.raises(exceptions.NotAcceptable):
            self.select_renderer(request)

    def test_media_type_parse_error(self):
        with mock.patch.object(
            mediatypes, 'parse_header_parameters', side_effect=ValueError
        ) as parse:
            media_type = _MediaType('application/json')
        parse.assert_called_once_with('application/json')
        assert media_type.full_type == ''
        assert media_type.params == {}

    def test_media_type_equality(self):
        one = _MediaType('application/json')
        same = _MediaType('application/json')
        assert one == same
        assert hash(one) == hash(same)
        assert one != _MediaType('text/html')
        assert one != _MediaType('application/json; indent=4')

    def test_parsed_media_type_precedence(self):
        wildcard = _MediaType('*/*')
        subtype = _MediaType('application/*')
        json = _MediaType('application/json')
        parameterized = _MediaType('application/json; indent=4')
        buckets = order_parsed_by_precedence([
            wildcard, json, subtype, parameterized, _MediaType('application/json'),
        ])
        assert buckets == [{parameterized}, {json}, {subtype}, {wildcard}]

    def test_accept_tokens_cached_on_request(self):
        token = 'application/json; indent=8'
        request = Request(factory.get('/', HTTP_ACCEPT=token))
        with mock.patch.object(
            mediatypes, 'parse_header_parameters',
            wraps=mediatypes.parse_header_parameters
        ) as parse:
            for _ in range(2):
                self.select_renderer(request)
            assert parse.call_args_list.count(mock.call(token)) == 1

            request = Request(factory.get('/', HTTP_ACCEPT=token))
            self.select_renderer(request)
            assert parse.call_args_list.count(mock.call(token)) == 2

    def test_q_zero_and_wildcard_precedence(self):
        cases = [
            (
                'application/json;q=0, text/html;q=1',
                self.renderers,
                'text/html',
                'text/html;q=1',
            ),
            (
                'text/html;q=0, */*;q=1',
                [MockHTMLRenderer(), MockJSONRenderer()],
                'application/json',
                'application/json;q=1',
            ),
            (
                'application/*;q=0, */*;q=1',
                [MockJSONRenderer(), MockHTMLRenderer()],
                'text/html',
                'text/html;q=1',
            ),
            (
                'application/*;q=0, application/json;q=0.5',
                [MockJSONRenderer(), MockHTMLRenderer()],
                'application/json',
                'application/json;q=0.5',
            ),
            (
                '*/*;q=0, text/html;q=0.5',
                self.renderers,
                'text/html',
                'text/html;q=0.5',
            ),
            (
                '*/*;q=0, application/*;q=0.5',
                [MockHTMLRenderer(), MockJSONRenderer()],
                'application/json',
                'application/json;q=0.5',
            ),
        ]
        for header, renderers, expected_renderer, expected_media_type in cases:
            with self.subTest(header=header):
                request = Request(factory.get('/', HTTP_ACCEPT=header))
                accepted_renderer, accepted_media_type = self.negotiator.select_renderer(
                    request, renderers
                )
                assert accepted_renderer.media_type == expected_renderer
                assert accepted_media_type == expected_media_type

    def test_all_renderers_q_zero_raises_not_acceptable(self):
        cases = [
            ('*/*;q=0', [MockJSONRenderer(), MockHTMLRenderer()]),
            ('application/json;q=0, text/html;q=0', [MockJSONRenderer(), MockHTMLRenderer()]),
            ('application/*;q=0, text/*;q=0', [MockJSONRenderer(), MockHTMLRenderer()]),
            ('text/html;q=0, */*;q=1', [MockHTMLRenderer()]),
        ]
        for header, renderers in cases:
            with self.subTest(header=header):
                request = Request(factory.get('/', HTTP_ACCEPT=header))
                with pytest.raises(exceptions.NotAcceptable):
                    self.negotiator.select_renderer(request, renderers)

    def test_q_zero_formats(self):
        for q_value in ('0', '0.', '0.0', '0.00', '0.000'):
            with self.subTest(q_value=q_value):
                request = Request(
                    factory.get('/', HTTP_ACCEPT=f'application/json;q={q_value}, text/html;q=1')
                )
                accepted_renderer, accepted_media_type = self.select_renderer(request)
                assert accepted_renderer.media_type == 'text/html'
                assert accepted_media_type == 'text/html;q=1'

    def test_positive_and_absent_q_values_preserve_upstream_ordering(self):
        cases = [
            (
                'text/html, application/json',
                self.renderers,
                'application/json',
                'application/json',
            ),
            (
                'text/html;q=0.9, application/json;q=0.1',
                self.renderers,
                'application/json',
                'application/json;q=0.1',
            ),
            (
                'text/*;q=0.9, application/json;q=0.1',
                [MockHTMLRenderer(), MockJSONRenderer()],
                'application/json',
                'application/json;q=0.1',
            ),
        ]
        for header, renderers, expected_renderer, expected_media_type in cases:
            with self.subTest(header=header):
                request = Request(factory.get('/', HTTP_ACCEPT=header))
                accepted_renderer, accepted_media_type = self.negotiator.select_renderer(
                    request, renderers
                )
                assert accepted_renderer.media_type == expected_renderer
                assert accepted_media_type == expected_media_type

    def test_q_zero_with_media_type_parameters(self):
        cases = [
            (
                'application/json; indent=4; q=0, application/json; indent=8; q=1',
                'application/json; indent=8; q=1',
            ),
            (
                'application/json; indent=4; q=0, application/json; q=1',
                'application/json; q=1',
            ),
            (
                'application/json; q=0, application/json; indent=4; q=1',
                'application/json; indent=4; q=1',
            ),
            (
                'application/json;a=1;q=0, application/json;a=1;b=2;q=1',
                'application/json;a=1;b=2;q=1',
            ),
            (
                'application/json;a=1;b=2;q=0, application/json;a=1;q=1',
                'application/json;a=1;q=1',
            ),
        ]
        for header, expected_media_type in cases:
            with self.subTest(header=header):
                request = Request(factory.get('/', HTTP_ACCEPT=header))
                accepted_renderer, accepted_media_type = self.negotiator.select_renderer(
                    request, [MockJSONRenderer()]
                )
                assert accepted_renderer.media_type == 'application/json'
                assert accepted_media_type == expected_media_type

    def test_q_zero_with_parameterized_renderer(self):
        cases = [
            (
                'application/openapi+json;version=2.0;q=0, */*;q=1',
                [MockOpenAPIRenderer(), MockHTMLRenderer()],
                'text/html',
            ),
            (
                'application/*;q=0, */*;version=2.0;q=1',
                [MockOpenAPIRenderer(), MockHTMLRenderer()],
                'text/html',
            ),
            (
                'application/openapi+json;q=0, */*;version=2.0;q=1',
                [MockOpenAPIRenderer(), MockHTMLRenderer()],
                'text/html',
            ),
            (
                'application/*;q=0, application/openapi+json;version=2.0;q=0.5',
                [MockJSONRenderer(), MockOpenAPIRenderer()],
                'application/openapi+json;version=2.0',
            ),
            (
                '*/*;q=0, application/openapi+json;version=2.0;q=0.5',
                [MockJSONRenderer(), MockOpenAPIRenderer()],
                'application/openapi+json;version=2.0',
            ),
        ]
        for header, renderers, expected_renderer in cases:
            with self.subTest(header=header):
                request = Request(factory.get('/', HTTP_ACCEPT=header))
                accepted_renderer, _ = self.negotiator.select_renderer(request, renderers)
                assert accepted_renderer.media_type == expected_renderer

    def test_duplicate_media_ranges_with_conflicting_q_zero(self):
        for header in (
            'application/json;q=0, application/json;q=1',
            'application/json;q=1, application/json;q=0',
            'application/json;a=1;q=0, application/json;a=1;q=1',
        ):
            with self.subTest(header=header):
                request = Request(factory.get('/', HTTP_ACCEPT=header))
                with pytest.raises(exceptions.NotAcceptable):
                    self.select_renderer(request)

            with self.subTest(header=header + ', text/html;q=1'):
                request = Request(
                    factory.get('/', HTTP_ACCEPT=header + ', text/html;q=1')
                )
                accepted_renderer, _ = self.select_renderer(request)
                assert accepted_renderer.media_type == 'text/html'

    def test_malformed_and_out_of_range_q_values_ignored(self):
        for bad_q in ('NaN', 'inf', '-0.1', '1.5', 'invalid', '', '-0', '0.0000'):
            with self.subTest(bad_q=bad_q):
                request = Request(
                    factory.get('/', HTTP_ACCEPT=f'application/json;q={bad_q}, text/html;q=1')
                )
                accepted_renderer, _ = self.select_renderer(request)
                assert accepted_renderer.media_type == 'application/json'

    def test_q_zero_with_format_suffix_and_override(self):
        class FormatJSONRenderer(MockJSONRenderer):
            format = 'json'

        class FormatHTMLRenderer(MockHTMLRenderer):
            format = 'html'

        renderers = [FormatJSONRenderer(), FormatHTMLRenderer()]
        request = Request(factory.get('/', HTTP_ACCEPT='application/json;q=0, text/html;q=1'))
        with pytest.raises(exceptions.NotAcceptable):
            self.negotiator.select_renderer(request, renderers, format_suffix='json')

        accepted_renderer, accepted_media_type = self.negotiator.select_renderer(
            request, renderers, format_suffix='html'
        )
        assert accepted_renderer.media_type == 'text/html'
        assert accepted_media_type == 'text/html;q=1'

        override_request = Request(
            factory.get('/?format=json', HTTP_ACCEPT='application/json;q=0, text/html;q=1')
        )
        with pytest.raises(exceptions.NotAcceptable):
            self.negotiator.select_renderer(override_request, renderers)

        allowed_override_request = Request(
            factory.get('/?format=json', HTTP_ACCEPT='text/html;q=0, */*;q=1')
        )
        accepted_renderer, accepted_media_type = self.negotiator.select_renderer(
            allowed_override_request, renderers
        )
        assert accepted_renderer.media_type == 'application/json'
        assert accepted_media_type == 'application/json;q=1'

    def test_mediatype_is_acceptable(self):
        for token in (
            'application/json;q=0',
            'application/json;q=0.',
            'application/json;q=0.0',
            'application/json;q=0.00',
            'application/json;q=0.000',
            'application/json;Q=0',
        ):
            with self.subTest(token=token):
                assert _MediaType(token).is_acceptable is False

        for token in (
            'application/json',
            'application/json;q=0.001',
            'application/json;q=0.5',
            'application/json;q=1',
            'application/json;q=NaN',
            'application/json;q=-0.1',
            'application/json;q=1.5',
            'application/json;q=0.0000',
            'application/json;q=-0',
        ):
            with self.subTest(token=token):
                assert _MediaType(token).is_acceptable is True


class BaseContentNegotiationTests(TestCase):

    def setUp(self):
        self.negotiator = BaseContentNegotiation()

    def test_raise_error_for_abstract_select_parser_method(self):
        with pytest.raises(NotImplementedError):
            self.negotiator.select_parser(None, None)

    def test_raise_error_for_abstract_select_renderer_method(self):
        with pytest.raises(NotImplementedError):
            self.negotiator.select_renderer(None, None)
