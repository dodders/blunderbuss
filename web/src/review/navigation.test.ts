import { actionForKey, isTyping, step } from "./navigation";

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

describe("isTyping", () => {
  const el = (html: string) => {
    document.body.innerHTML = html;
    return document.body.firstElementChild;
  };
  it("is true for text fields, text areas and selects", () => {
    expect(isTyping(el('<input type="text">'))).toBe(true);
    expect(isTyping(el("<input>"))).toBe(true);
    expect(isTyping(el('<input type="password">'))).toBe(true);
    expect(isTyping(el("<textarea></textarea>"))).toBe(true);
    expect(isTyping(el("<select></select>"))).toBe(true);
  });
  it("is false for checkboxes, buttons and the page, so arrows still step the board", () => {
    expect(isTyping(el('<input type="checkbox">'))).toBe(false);
    expect(isTyping(el('<input type="radio">'))).toBe(false);
    expect(isTyping(el("<button></button>"))).toBe(false);
    expect(isTyping(document.body)).toBe(false);
    expect(isTyping(null)).toBe(false);
  });
});
