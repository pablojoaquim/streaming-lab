# Start a TCP server socket (e.g., listen on port 8554).
# Accept client connections.
# Parse RTSP requests (they look like HTTP: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN).
# Respond with proper RTSP headers.
# On PLAY, start sending RTP packets via UDP.

import socket
import threading
import cv2
import struct

RTP_HEADER_SIZE = 12

def build_rtp_packet(payload, seq, timestamp, ssrc=12345):
    # RTP header (very simplified)
    header = struct.pack("!BBHII",
                         0x80,        # Version(2), P(0), X(0), CC(0)
                         96,          # Payload type (dynamic for video)
                         seq,         # Sequence number
                         timestamp,   # Timestamp
                         ssrc)        # SSRC
    return header + payload

def rtp_streaming(client_addr, video_source=0):
    cap = cv2.VideoCapture(video_source)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    seq = 0
    timestamp = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        # Encode frame as JPEG
        ret, jpeg = cv2.imencode(".jpg", frame)
        if not ret:
            continue
        payload = jpeg.tobytes()

        # RTP packet
        packet = build_rtp_packet(payload, seq, timestamp)
        sock.sendto(packet, client_addr)

        seq += 1
        timestamp += 3600  # arbitrary increment
        cv2.waitKey(30)

def rtsp_server():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.bind(("0.0.0.0", 8554))
    server_socket.listen(1)
    print("RTSP server listening on port 8554...")

    while True:
        client_socket, addr = server_socket.accept()
        print(f"Client connected: {addr}")
        request = client_socket.recv(1024).decode()
        print("Received RTSP request:\n", request)

        # Simplified RTSP response
        response = "RTSP/1.0 200 OK\r\nCSeq: 1\r\nSession: 12345678\r\n\r\n"
        client_socket.send(response.encode())

        # For now, just assume client listens at localhost:5004
        rtp_thread = threading.Thread(target=rtp_streaming, args=(("127.0.0.1", 5004),))
        rtp_thread.start()

if __name__ == "__main__":
    rtsp_server()

