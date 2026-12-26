import { expect, it } from "vitest";
import { playableAddress } from "./address";

it("moves from the loopback IP address to localhost and keeps the rest", () => {
  expect(playableAddress("http://127.0.0.1:8000/a?q=la%20verdad#clip")).toBe("http://localhost:8000/a?q=la%20verdad#clip");
});

it("leaves every other address alone", () => {
  expect(playableAddress("http://localhost:8000/")).toBeNull();
  expect(playableAddress("http://192.168.1.20:8000/")).toBeNull();
  expect(playableAddress("https://nas.local/")).toBeNull();
});
