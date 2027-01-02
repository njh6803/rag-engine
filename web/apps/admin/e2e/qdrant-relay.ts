// Qdrant 앞의 켜고 끌 수 있는 TCP 중계. e2e 준비(stack.ts)가 프로세스로 띄우고, 장면(qdrant.e2e.ts)이 조종 포트로 끄고 켠다.
// 끄면 듣기를 멈추고 열린 연결을 끊는다. 서버와 작업자는 Qdrant 가 멈춘 때처럼 연결을 거절당한다. 함께 쓰는 Qdrant 컨테이너는
// 건드리지 않는다.
//
// 쓰는 법: `node qdrant-relay.ts <듣는 포트> <Qdrant 호스트> <Qdrant 포트> <조종 포트>`. 조종 포트는 `GET /state` 가 켜져
// 있는지를 답하고 `PUT /state?up=true|false` 가 바꾼다. 둘 다 127.0.0.1 에만 연다.

import { createServer as createHttpServer } from "node:http";
import { connect, createServer, type Socket } from "node:net";

const LOOPBACK = "127.0.0.1";
const [listenPort, targetHost, targetPort, controlPort] = process.argv.slice(2);
if (
  listenPort === undefined ||
  targetHost === undefined ||
  targetPort === undefined ||
  controlPort === undefined
) {
  throw new Error("쓰는 법: qdrant-relay.ts <듣는 포트> <Qdrant 호스트> <Qdrant 포트> <조종 포트>");
}

const open = new Set<Socket>();
const relay = createServer((client) => {
  const upstream = connect({ host: targetHost, port: Number(targetPort) });
  const close = (): void => {
    client.destroy();
    upstream.destroy();
  };
  for (const socket of [client, upstream]) {
    open.add(socket);
    socket.on("error", close);
    socket.once("close", () => {
      open.delete(socket);
      close();
    });
  }
  client.pipe(upstream);
  upstream.pipe(client);
});

function turnOn(): Promise<void> {
  if (relay.listening) {
    return Promise.resolve();
  }
  return new Promise((resolve, reject) => {
    relay.once("error", reject);
    relay.listen(Number(listenPort), LOOPBACK, () => {
      relay.off("error", reject);
      resolve();
    });
  });
}

function turnOff(): Promise<void> {
  if (!relay.listening) {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    // 듣기를 먼저 멈춘 뒤 열린 연결을 끊는다. `close` 의 알림은 연결이 모두 끊긴 뒤에 온다.
    relay.close(() => {
      resolve();
    });
    for (const socket of open) {
      socket.destroy();
    }
  });
}

const control = createHttpServer((request, response) => {
  const address = new URL(request.url ?? "/", `http://${LOOPBACK}`);
  const wanted = address.searchParams.get("up");
  const changed =
    request.method === "PUT" && address.pathname === "/state" && wanted !== null
      ? wanted === "true"
        ? turnOn()
        : turnOff()
      : Promise.resolve();
  void changed.then(
    () => {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ up: relay.listening }));
    },
    () => {
      response.writeHead(500);
      response.end();
    },
  );
});

await turnOn();
control.listen(Number(controlPort), LOOPBACK);
