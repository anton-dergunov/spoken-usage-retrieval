import { expect, it } from "vitest";
import { embedRefusalMessage } from "./youtube.js";

it.each(["127.0.0.1", "192.168.1.20", "[::1]"])("blames the address of a page opened as %s", (hostname) => {
  expect(embedRefusalMessage(hostname)).toContain("opened by IP address");
});

it.each(["localhost", "nas.local", "10.example.com"])("blames the video on a page opened as %s", (hostname) => {
  expect(embedRefusalMessage(hostname)).toBe("This video does not allow embedded playback.");
});
