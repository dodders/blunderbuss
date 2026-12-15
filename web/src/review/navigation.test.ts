import { actionForKey, step } from "./navigation";

describe("step", () => {
  it("moves one ply and clamps at both ends", () => {
    expect(step(0, 10, "next")).toBe(1);
    expect(step(10, 10, "next")).toBe(10);
    expect(step(3, 10, "prev")).toBe(2);
    expect(step(0, 10, "prev")).toBe(0);
  });
  it("jumps to first and last", () => {
    expect(step(5, 10, "first")).toBe(0);
    expect(step(5, 10, "last")).toBe(10);
  });
  it("does nothing for flip", () => {
    expect(step(5, 10, "flip")).toBe(5);
  });
});

describe("actionForKey", () => {
  it.each([
    ["ArrowRight", "next"],
    ["ArrowLeft", "prev"],
    ["Home", "first"],
    ["End", "last"],
    ["ArrowUp", "first"],
    ["ArrowDown", "last"],
    ["f", "flip"],
    ["F", "flip"],
  ])("%s -> %s", (key, action) => {
    expect(actionForKey(key, { shift: false })).toBe(action);
  });
  it("ignores other keys and shifted arrows (key moments come in a later phase)", () => {
    expect(actionForKey("x", { shift: false })).toBeNull();
    expect(actionForKey("ArrowRight", { shift: true })).toBeNull();
  });
});
