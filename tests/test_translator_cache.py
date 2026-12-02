from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import threading

import pytest

from src.config.schema import AppConfig
from src.platform_factory import create_translator
from src.translator.cache import TranslationCache
from src.translator.openai_compat import TranslationError


@contextmanager
def endpoint(reply):
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, self.headers['Authorization'], request))
            code, body = reply(request)
            payload = json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        t = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        t.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/v1', requests
        finally:
            server.shutdown()
            t.join()


def test_real_http_cache_dedup_order_target_language():
    def reply(req):
        texts = json.loads(req['messages'][1]['content'])
        return 200, {'choices': [{'message': {'content': json.dumps([f'译:{t}' for t in texts])}}]}

    with endpoint(reply) as (base, requests):
        cfg = AppConfig(api_base=base, api_key='sample-credential', model='local-translation',
                        translator_provider='openai_compat')
        tr = create_translator(cfg)
        assert tr.translate_batch(['red', 'blue', 'red', ' '], 'en', 'ja') == ['译:red', '译:blue', '译:red', ' ']
        assert tr.translate('red', 'en', 'ja') == '译:red'
        assert len(requests) == 1
        tr.translate('red', 'en', 'zh')
        assert len(requests) == 2
        path, auth, request = requests[0]
        assert (path, auth, request['model']) == ('/v1/chat/completions', 'Bearer sample-credential', cfg.model)
        assert json.loads(request['messages'][1]['content']) == ['red', 'blue']
        assert 'en → ja' in request['messages'][0]['content']


@pytest.mark.parametrize('code, expected', [(401, 'API key 无效'), (429, '限流'), (502, 'HTTP 502'), (200, '格式错误')])
def test_http_errors_no_secret_or_ocr_text_in_logs(code, expected, caplog):
    secret = 'test-sensitive-key'
    caplog.set_level(logging.DEBUG)
    def reply(req):
        return code, {'error': secret, 'choices': [{'message': {'content': json.dumps([secret, secret])}}]}
    with endpoint(reply) as (base, requests):
        tr = create_translator(AppConfig(api_base=base, api_key=secret))
        with pytest.raises(TranslationError, match=expected) as caught:
            tr.translate('private-ocr-screen', 'en', 'ja')
        assert len(requests) == 1
    assert secret not in str(caught.value) + caplog.text
    assert 'private-ocr-screen' not in str(caught.value) + caplog.text


def test_short_local_key_and_extra_url_segment():
    with endpoint(lambda req: (200, {'choices': [{'message': {'content': '["ok"]'}}]})) as (base, requests):
        tr = create_translator(AppConfig(api_base=base + '/custom-x', api_key='x'))
        assert tr.translate('text', 'fr', 'en') == 'ok'
        assert requests[0][0] == '/v1/custom-x/chat/completions'


def test_empty_batches_no_key_and_missing_key():
    tr = create_translator(AppConfig())
    assert tr.translate_batch([], 'auto', 'zh') == []
    with pytest.raises(TranslationError, match='填写'):
        tr.translate('hello', 'auto', 'zh')


def test_lru_cache_capacity_and_language_isolation():
    cache = TranslationCache(max_entries=2)
    cache.put('red', '红', 'en', 'zh')
    cache.put('blue', '蓝', 'en', 'zh')
    assert cache.get('red', 'en', 'zh') == '红'
    cache.put('red', '赤', 'en', 'ja')
    assert cache.get('blue', 'en', 'zh') is None
    assert cache.get('red', 'en', 'ja') == '赤'
    assert cache.get('red', 'en', 'zh') == '红'
