"use client";

/**
 * Lightweight, zero-server-cost WebRTC P2P helpers using free public STUN servers.
 * Video flows directly encrypted (DTLS-SRTP) between the café phone camera and the
 * owner's browser — zero video bytes are ever stored or relayed on CAFFÉA cloud servers.
 */

export const FREE_STUN_SERVERS: RTCIceServer[] = [
  { urls: "stun:stun.l.google.com:19302" },
  { urls: "stun:stun1.l.google.com:19302" },
  { urls: "stun:stun.cloudflare.com:3478" },
];

export function waitForIceGatheringComplete(
  pc: RTCPeerConnection,
  timeoutMs = 3500
): Promise<void> {
  if (pc.iceGatheringState === "complete") {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      pc.removeEventListener("icegatheringstatechange", onState);
      window.clearTimeout(timer);
      resolve();
    };
    const onState = () => {
      if (pc.iceGatheringState === "complete") {
        done();
      }
    };
    const timer = window.setTimeout(done, timeoutMs);
    pc.addEventListener("icegatheringstatechange", onState);
  });
}

export async function createViewerPeerAndOffer(
  onTrack: (stream: MediaStream) => void,
  onConnectionChange?: (state: RTCPeerConnectionState) => void
): Promise<{ pc: RTCPeerConnection; offerSdp: string }> {
  const pc = new RTCPeerConnection({ iceServers: FREE_STUN_SERVERS });
  pc.addTransceiver("video", { direction: "recvonly" });

  pc.ontrack = (ev) => {
    const remote = ev.streams[0];
    if (remote) {
      onTrack(remote);
    } else {
      const ms = new MediaStream([ev.track]);
      onTrack(ms);
    }
  };
  if (onConnectionChange) {
    pc.onconnectionstatechange = () => onConnectionChange(pc.connectionState);
  }

  const offer = await pc.createOffer();
  await pc.setLocalDescription(offer);
  await waitForIceGatheringComplete(pc, 3500);

  const localSdp = pc.localDescription?.sdp ?? offer.sdp ?? "";
  return { pc, offerSdp: localSdp };
}

export async function createCameraAnswerPeer(
  localStream: MediaStream,
  offerSdp: string,
  onConnectionChange?: (state: RTCPeerConnectionState) => void
): Promise<{ pc: RTCPeerConnection; answerSdp: string }> {
  const pc = new RTCPeerConnection({ iceServers: FREE_STUN_SERVERS });
  for (const track of localStream.getVideoTracks()) {
    pc.addTrack(track, localStream);
  }
  if (onConnectionChange) {
    pc.onconnectionstatechange = () => onConnectionChange(pc.connectionState);
  }

  await pc.setRemoteDescription({ type: "offer", sdp: offerSdp });
  const answer = await pc.createAnswer();
  await pc.setLocalDescription(answer);
  await waitForIceGatheringComplete(pc, 3500);

  const localSdp = pc.localDescription?.sdp ?? answer.sdp ?? "";
  return { pc, answerSdp: localSdp };
}
