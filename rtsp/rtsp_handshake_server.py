# rtsp_handshake_server.py
import socket
import threading
import random
import time

SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8554

def parse_rtsp_request(data):
    lines = data.split("\r\n")
    request_line = lines[0].split()
    if len(request_line) < 3:
        return None
    method, uri, version = request_line
    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        parts = line.split(":", 1)
        if len(parts) == 2:
            headers[parts[0].strip()] = parts[1].strip()
    return {"method": method, "uri": uri, "version": version, "headers": headers}

def build_response(status_code, reason, headers=None, body=None, cseq=None, session=None):
    if headers is None:
        headers = {}
    status_line = f"RTSP/1.0 {status_code} {reason}\r\n"
    if cseq:
        headers["CSeq"] = str(cseq)
    if session:
        headers["Session"] = str(session)
    if body:
        headers["Content-Length"] = str(len(body))
    headers_lines = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
    resp = status_line + headers_lines + "\r\n"
    if body:
        resp += body
    return resp

def client_thread(conn, addr):
    print(f"[RTSP] Client connected: {addr}")
    session_id = random.randint(1000000, 9999999)
    client_rtp_port = None
    try:
        while True:
            data = b""
            # simple recv; for the toy example this is enough
            part = conn.recv(4096)
            if not part:
                print("[RTSP] connection closed by client")
                break
            data += part
            text = data.decode(errors="ignore")
            # RTSP requests end with \r\n\r\n
            if "\r\n\r\n" not in text:
                # wait more (very simplistic)
                time.sleep(0.01)
                continue

            req = parse_rtsp_request(text)
            if not req:
                break
            method = req["method"]
            headers = req["headers"]
            cseq = headers.get("CSeq", "1")
            print(f"\n[RTSP] Received {method} (CSeq: {cseq}) from {addr}")
            # Respond to methods
            if method == "OPTIONS":
                hdrs = {"Public": "OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN"}
                resp = build_response(200, "OK", headers=hdrs, cseq=cseq)
                conn.sendall(resp.encode())
                print("[RTSP] Sent OPTIONS response")
            elif method == "DESCRIBE":
                # Minimal SDP
                sdp = (
                    "v=0\r\n"
                    "o=- 0 0 IN IP4 127.0.0.1\r\n"
                    "s=TestStream\r\n"
                    "c=IN IP4 127.0.0.1\r\n"
                    "t=0 0\r\n"
                    "m=video 0 RTP/AVP 96\r\n"
                    "a=rtpmap:96 JPEG/90000\r\n"
                )
                hdrs = {"Content-Type": "application/sdp"}
                resp = build_response(200, "OK", headers=hdrs, body=sdp, cseq=cseq)
                conn.sendall(resp.encode())
                print("[RTSP] Sent DESCRIBE + SDP")
            elif method == "SETUP":
                # parse Transport header to find client_port
                transport = headers.get("Transport", "")
                # expected "RTP/AVP;unicast;client_port=5004-5005"
                client_port = None
                for part in transport.split(";"):
                    if part.startswith("client_port"):
                        client_port = int(part.split("=")[1].split("-")[0])
                if client_port is None:
                    # bad request
                    resp = build_response(400, "Bad Request", cseq=cseq)
                    conn.sendall(resp.encode())
                else:
                    client_rtp_port = client_port
                    # respond with server_port (we choose arbitrary)
                    server_port = 6970
                    transport_reply = f"RTP/AVP;unicast;client_port={client_rtp_port};server_port={server_port}"
                    hdrs = {"Transport": transport_reply}
                    resp = build_response(200, "OK", headers=hdrs, cseq=cseq, session=session_id)
                    conn.sendall(resp.encode())
                    print(f"[RTSP] SETUP: client_port={client_rtp_port}, session={session_id}")
            elif method == "PLAY":
                # In this phase we won't actually stream yet; just acknowledge.
                hdrs = {"RTP-Info": f"url={req['uri']};seq=0"}
                resp = build_response(200, "OK", headers=hdrs, cseq=cseq, session=session_id)
                conn.sendall(resp.encode())
                print("[RTSP] PLAY acknowledged (streaming not enabled in phase 1)")
            elif method == "TEARDOWN":
                resp = build_response(200, "OK", cseq=cseq, session=session_id)
                conn.sendall(resp.encode())
                print("[RTSP] TEARDOWN - closing session")
                break
            else:
                resp = build_response(501, "Not Implemented", cseq=cseq)
                conn.sendall(resp.encode())
    except ConnectionResetError:
        print("[RTSP] Connection reset by peer")
    except Exception as e:
        print("[RTSP] Exception:", e)
    finally:
        conn.close()
        print(f"[RTSP] client {addr} disconnected")

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((SERVER_HOST, SERVER_PORT))
    sock.listen(5)
    print(f"[RTSP] Listening on {SERVER_HOST}:{SERVER_PORT}")
    try:
        while True:
            conn, addr = sock.accept()
            th = threading.Thread(target=client_thread, args=(conn, addr), daemon=True)
            th.start()
    except KeyboardInterrupt:
        print("\n[RTSP] Shutting down server")
    finally:
        sock.close()

if __name__ == "__main__":
    main()
