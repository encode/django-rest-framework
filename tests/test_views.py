import copy
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import path
from django.views.decorators.vary import vary_on_headers

from rest_framework import authentication, renderers, status, versioning
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.settings import APISettings, api_settings
from rest_framework.test import APIRequestFactory
from rest_framework.utils import mediatypes
from rest_framework.views import APIView

factory = APIRequestFactory()

JSON_ERROR = 'JSON parse error - Expecting value:'


class BasicView(APIView):
    def get(self, request, *args, **kwargs):
        return Response({'method': 'GET'})

    def post(self, request, *args, **kwargs):
        return Response({'method': 'POST', 'data': request.data})


@api_view(['GET', 'POST', 'PUT', 'PATCH'])
def basic_view(request):
    if request.method == 'GET':
        return {'method': 'GET'}
    elif request.method == 'POST':
        return {'method': 'POST', 'data': request.data}
    elif request.method == 'PUT':
        return {'method': 'PUT', 'data': request.data}
    elif request.method == 'PATCH':
        return {'method': 'PATCH', 'data': request.data}


class ErrorView(APIView):
    def get(self, request, *args, **kwargs):
        raise Exception


def custom_handler(exc, context):
    if isinstance(exc, SyntaxError):
        return Response({'error': 'SyntaxError'}, status=400)
    return Response({'error': 'UnknownError'}, status=500)


class OverriddenSettingsView(APIView):
    settings = APISettings({'EXCEPTION_HANDLER': custom_handler})

    def get(self, request, *args, **kwargs):
        raise SyntaxError('request is invalid syntax')


@api_view(['GET'])
def error_view(request):
    raise Exception


def sanitise_json_error(error_dict):
    """
    Exact contents of JSON error messages depend on the installed version
    of json.
    """
    ret = copy.copy(error_dict)
    chop = len(JSON_ERROR)
    ret['detail'] = ret['detail'][:chop]
    return ret


class ClassBasedViewIntegrationTests(TestCase):
    def setUp(self):
        self.view = BasicView.as_view()

    def test_400_parse_error(self):
        request = factory.post('/', 'f00bar', content_type='application/json')
        response = self.view(request)
        expected = {
            'detail': JSON_ERROR
        }
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert sanitise_json_error(response.data) == expected

    def test_accept_tokens_cached_for_error_response(self):
        token = 'text/plain; version=1'
        with mock.patch.object(
            mediatypes, 'parse_header_parameters',
            wraps=mediatypes.parse_header_parameters
        ) as parse:
            response = self.view(factory.get('/', HTTP_ACCEPT=token))
        assert response.status_code == status.HTTP_406_NOT_ACCEPTABLE
        assert parse.call_args_list.count(mock.call(token)) == 1


@api_view(['GET'])
@vary_on_headers('X-Some-Header,X-Other-Header')
def vary_headers_with_default_view(request):
    return Response({'method': 'GET'})


class CustomVaryHeadersView(APIView):
    def get(self, request, *args, **kwargs):
        # These will be merged with the Vary header in the response.
        self.headers["Vary"] = "  X-Some-Header, X-Other-Header  , Cookie  "
        return Response(
            {'method': 'GET'},
            headers={'Vary': 'X-Foo-Header,X-Bar-Header'},
        )


class VaryHeaderTests(TestCase):
    def test_default_vary_headers_merge_not_overwrite(self):
        response = vary_headers_with_default_view(factory.get('/'))
        vary = response['Vary'].split(', ')
        # "Accept" added, as JSON and Browsable renderers are enabled by default.
        assert sorted(vary) == ['Accept', 'X-Other-Header', 'X-Some-Header']

    def test_custom_vary_headers_merge_not_overwrite(self):
        view = CustomVaryHeadersView.as_view()
        response = view(factory.get('/'))
        vary = response['Vary'].split(', ')
        assert sorted(vary) == [
            'Cookie',
            'X-Bar-Header',
            'X-Foo-Header',
            'X-Other-Header',
            'X-Some-Header',
        ]


class FunctionBasedViewIntegrationTests(TestCase):
    def setUp(self):
        self.view = basic_view

    def test_400_parse_error(self):
        request = factory.post('/', 'f00bar', content_type='application/json')
        response = self.view(request)
        expected = {
            'detail': JSON_ERROR
        }
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert sanitise_json_error(response.data) == expected


class TestCustomExceptionHandler(TestCase):
    def setUp(self):
        self.DEFAULT_HANDLER = api_settings.EXCEPTION_HANDLER

        def exception_handler(exc, request):
            return Response('Error!', status=status.HTTP_400_BAD_REQUEST)

        api_settings.EXCEPTION_HANDLER = exception_handler

    def tearDown(self):
        api_settings.EXCEPTION_HANDLER = self.DEFAULT_HANDLER

    def test_class_based_view_exception_handler(self):
        view = ErrorView.as_view()

        request = factory.get('/', content_type='application/json')
        response = view(request)
        expected = 'Error!'
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == expected

    def test_function_based_view_exception_handler(self):
        view = error_view

        request = factory.get('/', content_type='application/json')
        response = view(request)
        expected = 'Error!'
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == expected


class AllowedVersionsQueryParameterVersioning(versioning.QueryParameterVersioning):
    allowed_versions = ['v1']


class VersionedTokenView(APIView):
    authentication_classes = [authentication.TokenAuthentication]
    renderer_classes = [renderers.JSONRenderer, renderers.BrowsableAPIRenderer]
    versioning_class = AllowedVersionsQueryParameterVersioning

    def get(self, request, *args, **kwargs):
        return Response({'version': request.version})


class BrowsableFirstTokenView(APIView):
    authentication_classes = [authentication.TokenAuthentication]
    renderer_classes = [renderers.BrowsableAPIRenderer, renderers.JSONRenderer]

    def get(self, request, *args, **kwargs):
        return Response({})


urlpatterns = [
    path('versioned/', VersionedTokenView.as_view()),
    path('browsable-first/', BrowsableFirstTokenView.as_view()),
]


@override_settings(ROOT_URLCONF='tests.test_views')
class TestErrorBeforeAuthentication(TestCase):
    """
    An exception raised before authentication has run (here, an invalid
    version) must not turn into a server error when the error response is
    rendered by a renderer that accesses `request.user`.
    """
    def test_invalid_version_and_invalid_token_browsable_api(self):
        response = self.client.get(
            '/versioned/?version=v9',
            HTTP_ACCEPT='text/html',
            HTTP_AUTHORIZATION='Token invalid token',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'Invalid version in query parameter.' in response.content.decode()

    def test_invalid_version_without_credentials_browsable_api(self):
        response = self.client.get(
            '/versioned/?version=v9',
            HTTP_ACCEPT='text/html',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_invalid_version_and_invalid_token_json(self):
        response = self.client.get(
            '/versioned/?version=v9',
            HTTP_AUTHORIZATION='Token invalid token',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {'detail': 'Invalid version in query parameter.'}

    def test_unknown_format_and_invalid_token_browsable_api_first(self):
        response = self.client.get(
            '/browsable-first/?format=unknown',
            HTTP_AUTHORIZATION='Token invalid token',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestCustomSettings(TestCase):
    def setUp(self):
        self.view = OverriddenSettingsView.as_view()

    def test_get_exception_handler(self):
        request = factory.get('/', content_type='application/json')
        response = self.view(request)
        assert response.status_code == 400
        assert response.data == {'error': 'SyntaxError'}


class TestLoginRequiredMiddlewareCompat(TestCase):
    def test_class_based_view_opted_out(self):
        class_based_view = BasicView.as_view()
        assert class_based_view.login_required is False

    def test_function_based_view_opted_out(self):
        assert basic_view.login_required is False
