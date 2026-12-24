"""시험용 가짜 서버: 닫은 뒤 스레드도 오류 출력도 남기지 않는다."""

import socket
import threading

from fake_folio import KEY, FakeFolio


def test_close_waits_for_a_reply_the_client_gave_up_on(capfd):
    before = set(threading.enumerate())
    folio = FakeFolio()
    folio.delay = 0.3
    with socket.create_connection(("127.0.0.1", folio.server.server_port)) as s:
        s.sendall(f"GET /mcp/inbox HTTP/1.0\r\nX-API-Key: {KEY}\r\n\r\n".encode())
        while not folio.calls:
            pass
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")  # 끊기를 바로 알린다
    folio.close()
    folio.thread.join(1)
    assert set(threading.enumerate()) <= before
    assert capfd.readouterr().err == ""
