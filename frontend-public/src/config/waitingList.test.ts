import { describe, expect, it } from "vitest";
import { isOpenPath, WAITING_LIST_ON, waitingListRedirect } from "./waitingList";

// backend/tests/test_waiting_list.py checks the server's reading of the same file against the same addresses.
describe("waiting-list mode", () => {
  it.each([
    ["/", ""],
    ["/pl", ""],
    ["/privacy", ""],
    ["/pl/privacy", ""],
    ["/diseases/fd", ""],
    ["/pl/diseases/fd/tests/", ""],
    ["/pl/doctors", "?disease=fd&loc=x"],
    ["/trials", "?disease=fd"],
    ["/pl/doctor/dowgierd", ""],
  ])("keeps %s%s open", (pathname, search) => {
    expect(waitingListRedirect(pathname, search, true)).toBeNull();
  });

  it.each([
    ["/about", "", "/"],
    ["/pl/about", "", "/pl"],
    ["/diseases", "", "/"],
    ["/pl/diseases/mas", "", "/pl"],
    ["/diseases/fd/guidelines", "", "/"],
    ["/doctors", "", "/"],
    ["/pl/doctors", "?disease=mas", "/pl"],
    ["/doctor", "", "/"],
    ["/start-research", "", "/"],
    ["/account", "", "/"],
  ])("sends %s%s to the waiting list", (pathname, search, target) => {
    expect(waitingListRedirect(pathname, search, true)).toBe(target);
  });

  it("changes nothing when the mode is off, which it is unless the build sets VITE_WAITING_LIST=on", () => {
    expect(WAITING_LIST_ON).toBe(false);
    expect(waitingListRedirect("/about", "")).toBeNull();
    expect(waitingListRedirect("/about", "", false)).toBeNull();
  });

  it("reads an entry as an exact path, a required query value or a prefix", () => {
    expect(isOpenPath("/a", "", ["/a"])).toBe(true);
    expect(isOpenPath("/a/b", "", ["/a"])).toBe(false);
    expect(isOpenPath("/a", "?k=v", ["/a?k=v"])).toBe(true);
    expect(isOpenPath("/a", "?k=w", ["/a?k=v"])).toBe(false);
    expect(isOpenPath("/a/x", "", ["/a/*"])).toBe(true);
    expect(isOpenPath("/a/", "", ["/a/*"])).toBe(false);
  });
});
