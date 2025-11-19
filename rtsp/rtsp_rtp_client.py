# rtsp_rtp_client.py
import socket
import time
import struct
import cv2
import numpy as np
import threading

SERVER = "127.0.0.1"
PORT = 8554
RESOURCE = "rtsp://127.0.0.1/test"
CLIENT_RTP_PORT = 5004
PAYLOAD_HEADER_SIZE = 12

def send_recv(sock, msg):
    print("----- Request -----")
    print(msg)
    sock.sendall(msg.encode())
    resp = sock.recv(8192).decode(errors="ignore")
    print("----- Response -----")
    print(resp)
    return resp

def rtp_receiver(stop_event):
    udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_sock.bind(("0.0.0.0", CLIENT_RTP_PORT))
    udp_sock.settimeout(1.0)
    print(f"[RTP-CLIENT] Listening on UDP {CLIENT_RTP_PORT}")

    frame_buffers = {}  # timestamp -> list of payloads (in arrival order)
    try:
        while not stop_event.is_set():
            try:
                packet, addr = udp_sock.recvfrom(65536)
            except socket.timeout:
                continue
            if len(packet) <= PAYLOAD_HEADER_SIZE:
                continue
            # parse RTP header
            b0, b1, seq, timestamp, ssrc = struct.unpack("!BBHII", packet[:12])
            marker = (b1 & 0x80) >> 7
            payload = packet[12:]
            # append payload to buffer for this timestamp
            if timestamp not in frame_buffers:
                frame_buffers[timestamp] = []
            frame_buffers[timestamp].append((seq, payload, marker))

            # if marker==1 -> last packet of frame: attempt reassembly
            if marker == 1:
                parts = frame_buffers.pop(timestamp, [])
                # sort by sequence number (best-effort)
                parts.sort(key=lambda x: x[0])
                payload_all = b"".join([p for (_, p, _) in parts])
                # decode JPEG
                arr = np.frombuffer(payload_all, dtype=np.uint8)
                frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frame is not None:
                    cv2.imshow("RTSP/RTP Client", frame)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        stop_event.set()
                        break
    except Exception as e:
        print("[RTP-CLIENT] Exception:", e)
    finally:
        udp_sock.close()
        cv2.destroyAllWindows()
        print("[RTP-CLIENT] RTP receiver stopped")

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((SERVER, PORT))
    stop_event = threading.Event()
    rtp_thread = threading.Thread(target=rtp_receiver, args=(stop_event,), daemon=True)
    try:
        # OPTIONS
        req1 = f"OPTIONS {RESOURCE} RTSP/1.0\r\nCSeq: 1\r\n\r\n"
        send_recv(sock, req1)
        time.sleep(0.05)

        # DESCRIBE
        req2 = f"DESCRIBE {RESOURCE} RTSP/1.0\r\nCSeq: 2\r\nAccept: application/sdp\r\n\r\n"
        send_recv(sock, req2)
        time.sleep(0.05)

        # SETUP (we tell server to send RTP to CLIENT_RTP_PORT)
        req3 = (f"SETUP {RESOURCE}/trackID=0 RTSP/1.0\r\n"
                f"CSeq: 3\r\n"
                f"Transport: RTP/AVP;unicast;client_port={CLIENT_RTP_PORT}-{CLIENT_RTP_PORT+1}\r\n\r\n")
        resp3 = send_recv(sock, req3)
        # extract session
        session_line = [l for l in resp3.split("\r\n") if l.startswith("Session:")]
        session = session_line[0].split(":",1)[1].strip() if session_line else None
        print("[CLIENT] Session =", session)
        time.sleep(0.05)

        # start RTP listener
        rtp_thread.start()
        time.sleep(0.1)

        # PLAY
        req4 = (f"PLAY {RESOURCE} RTSP/1.0\r\n"
                f"CSeq: 4\r\n"
                + (f"Session: {session}\r\n" if session else "") +
                "\r\n")
        send_recv(sock, req4)
        print("[CLIENT] PLAY sent. Receiving RTP video... Press 'q' on the window to stop.")

        # keep client alive until user quits
        while not stop_event.is_set():
            time.sleep(0.1)

        # TEARDOWN
        teardown = f"TEARDOWN {RESOURCE} RTSP/1.0\r\nCSeq: 5\r\nSession: {session}\r\n\r\n"
        send_recv(sock, teardown)
    except Exception as e:
        print("Exception:", e)
    finally:
        stop_event.set()
        rtp_thread.join(timeout=1.0)
        sock.close()

if __name__ == "__main__":
    main()
