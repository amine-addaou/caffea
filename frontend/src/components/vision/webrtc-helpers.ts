"use client";

/**
 * High-Definition zero-server-cost WebRTC P2P helpers using free public STUN servers.
 * Video flows directly encrypted (DTLS-SRTP) between the café phone camera and the
 * owner's browser — zero video bytes are ever stored or relayed on CAFFÉA cloud servers.
 *
 * Explicitly locks WebRTC encoder parameters to `maintain-resolution` + 3 Mbps HD bitrate
 * + `contentHint = "detail"` so distant people, tables, drinks & stock stay razor-sharp.
 */

export const FREE_STUN_SERVERS: RTCIceServer[] = [
  { urls: "stun:stun.l.google.com:19302" },
  { urls: "stun:stun1.l.google.com:19302" },
  { urls: "stun:stun.cloudflare.com:3478" },
];

const TARGET_MAX_BITRATE_BPS = 4_500_000;
const TARGET_MAX_BITRATE_KBPS = 4500;

/**
 * Hint Chrome/Safari WebRTC SDP to start in high definition (1.5 -> 3.0 Mbps)
 * instead of starting at blurry 300 kbps default ramp-up.
 */
function boostVideoSdpBitrate(sdp: string, maxKbps = TARGET_MAX_BITRATE_KBPS): string {
  if (!sdp || !sdp.includes("m=video")) return sdp;
  const lines = sdp.split("\r\n");
  const out: string[] = [];
  let inVideoSection = false;
  let insertedBandwidth = false;

  for (const line of lines) {
    if (line.startsWith("m=video")) {
      inVideoSection = true;
      insertedBandwidth = false;
      out.push(line);
      continue;
    }
    if (line.startsWith("m=") && !line.startsWith("m=video")) {
      inVideoSection = false;
    }

    if (inVideoSection && line.startsWith("b=AS:")) {
      out.push(`b=AS:${maxKbps}`);
      insertedBandwidth = true;
      continue;
    }

    if (inVideoSection && line.startsWith("a=fmtp:")) {
      const hasStart = line.includes("x-google-start-bitrate");
      if (!hasStart) {
        out.push(
          `${line};x-google-min-bitrate=1500;x-google-start-bitrate=2800;x-google-max-bitrate=${maxKbps}`
        );
        continue;
      }
    }

    out.push(line);
    if (inVideoSection && !insertedBandwidth && line.startsWith("c=IN")) {
      out.push(`b=AS:${maxKbps}`);
      insertedBandwidth = true;
    }
  }
  return out.join("\r\n");
}

async function applyHighDetailSenderParams(sender: RTCRtpSender): Promise<void> {
  try {
    const params = sender.getParameters();
    if (!params.encodings || params.encodings.length === 0) {
      params.encodings = [{}];
    }
    const enc = params.encodings[0];
    if (enc) {
      enc.maxBitrate = TARGET_MAX_BITRATE_BPS;
      enc.scaleResolutionDownBy = 1.0;
      enc.maxFramerate = 30;
    }
    (params as RTCRtpSendParameters & { degradationPreference?: string }).degradationPreference =
      "maintain-resolution";
    await sender.setParameters(params);
  } catch {
    // Some mobile WebViews ignore optional RTCRtpEncodingParameters; fail softly.
  }
}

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

  const localSdp = boostVideoSdpBitrate(pc.localDescription?.sdp ?? offer.sdp ?? "");
  return { pc, offerSdp: localSdp };
}

export async function createCameraAnswerPeer(
  localStream: MediaStream,
  offerSdp: string,
  onConnectionChange?: (state: RTCPeerConnectionState) => void
): Promise<{ pc: RTCPeerConnection; answerSdp: string }> {
  const pc = new RTCPeerConnection({ iceServers: FREE_STUN_SERVERS });
  const senders: RTCRtpSender[] = [];
  for (const track of localStream.getVideoTracks()) {
    try {
      // Tell WebRTC encoder to preserve crisp spatial resolution for distant subjects & cups
      if ("contentHint" in track) {
        track.contentHint = "detail";
      }
    } catch {
      // Ignore read-only contentHint on unsupported browsers
    }
    senders.push(pc.addTrack(track, localStream));
  }
  if (onConnectionChange) {
    pc.onconnectionstatechange = () => onConnectionChange(pc.connectionState);
  }

  await pc.setRemoteDescription({ type: "offer", sdp: offerSdp });
  const answer = await pc.createAnswer();
  await pc.setLocalDescription(answer);
  for (const sender of senders) {
    await applyHighDetailSenderParams(sender);
  }
  await waitForIceGatheringComplete(pc, 3500);

  const localSdp = boostVideoSdpBitrate(pc.localDescription?.sdp ?? answer.sdp ?? "");
  return { pc, answerSdp: localSdp };
}
