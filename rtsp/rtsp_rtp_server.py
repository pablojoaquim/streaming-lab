# rtsp_rtp_server.py
import socket
import threading
import random
import time
import struct
import cv2

SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8554
CHUNK_SIZE = 1200  # payload chunk to keep UDP packets small
PAYLOAD_TYPE = 26  # JPEG payload type (common assignment)

def build_rtp_header(seq, timestamp, ssrc=0x12345678, marker=0, payload_type=PAYLOAD_TYPE):
    # RTP header: 12 bytes
    # 0: V=2,P=0,X=0,CC=0 -> 0x80
    b0 = 0x80
    # 1: M bit + payload type (7 bits)
    b1 = (0x80 if marker else 0x00) | (payload_type & 0x7F)
    header = struct.pack("!BBHII", b0, b1, seq & 0xFFFF, timestamp & 0xFFFFFFFF, ssrc & 0xFFFFFFFF)
    return header

def rtp_stream_to(client_ip, client_port, video_source=0, stop_event=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cap = cv2.VideoCapture(video_source)
    if not cap.isOpened():
        print("[RTP] Cannot open video source")
        return

    seq = 0
    frame_no = 0
    ssrc = random.randint(0, 0xFFFFFFFF)
    print(f"[RTP] Streaming to {client_ip}:{client_port} (ssrc=0x{ssrc:08x})")

    try:
        while not stop_event.is_set():
            ret, frame = cap.read()
            if not ret:
                print("[RTP] Frame read failed, stopping")
                break
            # encode as JPEG
            ret, jpeg = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if not ret:
                continue
            payload = jpeg.tobytes()

            # Use a simple timestamp per frame (could be proportional to 90kHz clock)
            timestamp = int(frame_no * 3600)  # arbitrary increment per frame

            # fragment payload into CHUNK_SIZE pieces
            offset = 0
            total_len = len(payload)
            while offset < total_len:
                chunk = payload[offset: offset + CHUNK_SIZE]
                offset += CHUNK_SIZE
                # marker bit only on last chunk of this frame
                marker = 1 if offset >= total_len else 0
                header = build_rtp_header(seq, timestamp, ssrc=ssrc, marker=marker)
                packet = header + chunk
                sock.sendto(packet, (client_ip, client_port))
                seq = (seq + 1) & 0xFFFF
            frame_no += 1
            # pacing: ~30 fps -> sleep ~33ms; fine-tune to your camera
            time.sleep(1/30)
    except Exception as e:
        print("[RTP] Exception:", e)
    finally:
        cap.release()
        sock.close()
        print("[RTP] Streaming stopped")

# --- RTSP control (very similar to phase 1) ---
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
    rtp_thread = None
    rtp_stop = threading.Event()
    try:
        buffer = b""
        while True:
            part = conn.recv(4096)
            if not part:
                print("[RTSP] client closed connection")
                break
            buffer += part
            text = buffer.decode(errors="ignore")
            if "\r\n\r\n" not in text:
                continue
            # extract one request (naive)
            req_text, _, rest = text.partition("\r\n\r\n")
            buffer = rest.encode()  # remaining
            req = parse_rtsp_request(req_text + "\r\n\r\n")
            if not req:
                break
            method = req["method"]
            headers = req["headers"]
            cseq = headers.get("CSeq", "1")
            print(f"[RTSP] Received {method} (CSeq: {cseq}) from {addr}")

            if method == "OPTIONS":
                hdrs = {"Public": "OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN"}
                resp = build_response(200, "OK", headers=hdrs, cseq=cseq)
                conn.sendall(resp.encode())
            elif method == "DESCRIBE":
                sdp = (
                    "v=0\r\n"
                    "o=- 0 0 IN IP4 127.0.0.1\r\n"
                    "s=TestStream\r\n"
                    "c=IN IP4 127.0.0.1\r\n"
                    "t=0 0\r\n"
                    "m=video 0 RTP/AVP 26\r\n"
                    "a=rtpmap:26 JPEG/90000\r\n"
                )
                hdrs = {"Content-Type": "application/sdp"}
                resp = build_response(200, "OK", headers=hdrs, body=sdp, cseq=cseq)
                conn.sendall(resp.encode())
            elif method == "SETUP":
                transport = headers.get("Transport", "")
                client_port = None
                for part in transport.split(";"):
                    if part.strip().startswith("client_port"):
                        client_port = int(part.split("=")[1].split("-")[0])
                if client_port is None:
                    resp = build_response(400, "Bad Request", cseq=cseq)
                    conn.sendall(resp.encode())
                else:
                    client_rtp_port = client_port
                    server_port = random.randint(30000, 40000)
                    transport_reply = f"RTP/AVP;unicast;client_port={client_rtp_port};server_port={server_port}"
                    hdrs = {"Transport": transport_reply}
                    resp = build_response(200, "OK", headers=hdrs, cseq=cseq, session=session_id)
                    conn.sendall(resp.encode())
                    print(f"[RTSP] SETUP: client_port={client_rtp_port}, session={session_id}")
            elif method == "PLAY":
                resp = build_response(200, "OK", headers={"RTP-Info": f"url={req['uri']};seq=0"}, cseq=cseq, session=session_id)
                conn.sendall(resp.encode())
                print("[RTSP] PLAY received -> starting RTP stream")
                if client_rtp_port:
                    # start RTP thread targeted at client's UDP port
                    rtp_stop.clear()
                    rtp_thread = threading.Thread(target=rtp_stream_to, args=(addr[0], client_rtp_port, 0, rtp_stop), daemon=True)
                    rtp_thread.start()
                else:
                    print("[RTSP] No client_rtp_port known; cannot stream")
            elif method == "TEARDOWN":
                resp = build_response(200, "OK", cseq=cseq, session=session_id)
                conn.sendall(resp.encode())
                print("[RTSP] TEARDOWN received -> stopping")
                break
            else:
                resp = build_response(501, "Not Implemented", cseq=cseq)
                conn.sendall(resp.encode())
    except ConnectionResetError:
        print("[RTSP] Connection reset by peer")
    except Exception as e:
        print("[RTSP] Exception:", e)
    finally:
        try:
            rtp_stop.set()
        except:
            pass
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
