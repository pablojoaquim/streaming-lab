# rtsp_handshake_client.py
import socket
import time

SERVER = "127.0.0.1"
PORT = 8554
RESOURCE = "rtsp://127.0.0.1/test"

def send_recv(sock, msg):
    print("----- Request -----")
    print(msg)
    sock.sendall(msg.encode())
    resp = sock.recv(8192).decode(errors="ignore")
    print("----- Response -----")
    print(resp)
    return resp

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((SERVER, PORT))
    try:
        # OPTIONS
        req1 = f"OPTIONS {RESOURCE} RTSP/1.0\r\nCSeq: 1\r\n\r\n"
        send_recv(sock, req1)
        time.sleep(0.1)

        # DESCRIBE
        req2 = f"DESCRIBE {RESOURCE} RTSP/1.0\r\nCSeq: 2\r\nAccept: application/sdp\r\n\r\n"
        send_recv(sock, req2)
        time.sleep(0.1)

        # SETUP (ask server to send RTP to client port 5004)
        client_rtp = 5004
        req3 = (f"SETUP {RESOURCE}/trackID=0 RTSP/1.0\r\n"
                f"CSeq: 3\r\n"
                f"Transport: RTP/AVP;unicast;client_port={client_rtp}-{client_rtp+1}\r\n\r\n")
        resp3 = send_recv(sock, req3)
        # parse Session from resp3 (very simple parse)
        session_line = [l for l in resp3.split("\r\n") if l.startswith("Session:")]
        session = session_line[0].split(":",1)[1].strip() if session_line else None
        print("[CLIENT] Session =", session)
        time.sleep(0.1)

        # PLAY
        req4 = (f"PLAY {RESOURCE} RTSP/1.0\r\n"
                f"CSeq: 4\r\n"
                + (f"Session: {session}\r\n" if session else "") +
                "\r\n")
        send_recv(sock, req4)

        print("\n[CLIENT] Handshake done. (Phase 1). If you want, next step is enable RTP streaming.")
        print("[CLIENT] Sending TEARDOWN in 3 seconds then exit...")
        time.sleep(3)
        teardown = f"TEARDOWN {RESOURCE} RTSP/1.0\r\nCSeq: 5\r\nSession: {session}\r\n\r\n"
        send_recv(sock, teardown)
    except Exception as e:
        print("Exception:", e)
    finally:
        sock.close()

if __name__ == "__main__":
    main()
