# Connect to RTSP server (TCP).
# Send OPTIONS, SETUP, PLAY (you can hardcode for now).
# Listen on UDP port 5004 for RTP packets.
# Decode RTP → JPEG → display with OpenCV.

import socket
import struct
import cv2
import numpy as np

def parse_rtp_packet(packet):
    header = packet[:12]
    payload = packet[12:]
    return payload

def rtsp_client():
    # RTSP TCP control
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("127.0.0.1", 8554))
    sock.send(b"OPTIONS rtsp://localhost:8554/stream RTSP/1.0\r\nCSeq: 1\r\n\r\n")
    print(sock.recv(1024).decode())

    # RTP UDP data
    udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_sock.bind(("0.0.0.0", 5004))

    while True:
        packet, _ = udp_sock.recvfrom(65536)
        payload = parse_rtp_packet(packet)
        frame = cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_COLOR)
        if frame is not None:
            cv2.imshow("RTP Client", frame)
            if cv2.waitKey(1) == ord("q"):
                break

if __name__ == "__main__":
    rtsp_client()
