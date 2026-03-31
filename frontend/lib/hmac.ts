type JsonValue = null | boolean | number | string | JsonValue[] | { [key: string]: JsonValue };

type ControlSignablePacket = {
  session_id: string;
  seq: number;
  ts: number;
  cmd: string;
  payload: Record<string, unknown>;
};

function sortJsonValue(input: unknown): JsonValue {
  if (
    input === null ||
    typeof input === "string" ||
    typeof input === "number" ||
    typeof input === "boolean"
  ) {
    return input;
  }
  if (Array.isArray(input)) {
    return input.map((item) => sortJsonValue(item));
  }

  const source = typeof input === "object" && input !== null ? (input as Record<string, unknown>) : {};
  return Object.keys(source)
    .sort()
    .reduce<{ [key: string]: JsonValue }>((acc, key) => {
      acc[key] = sortJsonValue(source[key]);
      return acc;
    }, {});
}

function canonicalJson(input: ControlSignablePacket): string {
  return JSON.stringify(sortJsonValue(input));
}

function bytesToHex(bytes: Uint8Array): string {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function signControlPacket(packet: ControlSignablePacket, secret: string): Promise<string> {
  if (!secret) {
    throw new Error("Missing NEXT_PUBLIC_CONTROL_HMAC_SECRET");
  }
  const encoder = new TextEncoder();
  const cryptoKey = await window.crypto.subtle.importKey(
    "raw",
    encoder.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const signature = await window.crypto.subtle.sign("HMAC", cryptoKey, encoder.encode(canonicalJson(packet)));
  return bytesToHex(new Uint8Array(signature));
}
