import { test } from "node:test";
import assert from "node:assert/strict";

class FakeElement {
  constructor(tagName) {
    this.tagName = tagName;
    this.attributes = new Map();
    this.children = [];
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  getAttribute(name) {
    return this.attributes.get(name) ?? null;
  }

  appendChild(child) {
    this.children.push(child);
    return child;
  }
}

function fakeDocument({ deferBody = false } = {}) {
  const head = new FakeElement("head");
  const body = new FakeElement("body");
  const all = [];
  let domReady;
  const document = {
    body: deferBody ? null : body,
    head,
    addEventListener(type, callback, options) {
      if (type === "DOMContentLoaded" && options?.once) domReady = callback;
    },
    createElement(tagName) {
      const element = new FakeElement(tagName);
      all.push(element);
      return element;
    },
    querySelector(selector) {
      const match = selector.match(
        /^([a-z]+)\.([^[]+)\[(src|href)="(.*)"\]$/,
      );
      if (!match) return null;
      const [, tagName, className, attribute, value] = match;
      return (
        all.find(
          (element) =>
            element.tagName === tagName &&
            element.getAttribute("class") === className &&
            element.getAttribute(attribute) === value,
        ) ?? null
      );
    },
  };
  return {
    document,
    head,
    body,
    ready() {
      document.body = body;
      domReady?.();
    },
  };
}

function sourceUrl(label) {
  return new URL(
    `./src/utils/tdesign-icon-offline.ts?${label}`,
    import.meta.url,
  ).href;
}

test("offline guard blocks every supported TDesign CDN URL without network-capable nodes", async () => {
  const env = fakeDocument();
  globalThis.document = env.document;
  const { installTDesignIconOfflineGuard } = await import(sourceUrl("normal"));

  installTDesignIconOfflineGuard();
  assert.equal(env.body.children.length, 5);
  assert.equal(env.head.children.length, 5);
  for (const script of env.body.children) {
    assert.equal(script.tagName, "script");
    assert.equal(script.getAttribute("type"), "text/no-load");
    assert.match(script.getAttribute("src"), /^https:\/\/tdesign\.gtimg\.com\/icon\/0\.4\.[0-4]\/fonts\/index\.js$/);
    assert.equal(script.getAttribute("data-weknora-blocked-cdn"), "tdesign-icons");
  }
  for (const link of env.head.children) {
    assert.equal(link.tagName, "link");
    assert.equal(link.getAttribute("rel"), "preload-blocked");
    assert.match(link.getAttribute("href"), /^https:\/\/tdesign\.gtimg\.com\/icon\/0\.4\.[0-4]\/fonts\/index\.css$/);
    assert.equal(link.getAttribute("data-weknora-blocked-cdn"), "tdesign-icons");
  }

  installTDesignIconOfflineGuard();
  assert.equal(env.body.children.length, 5);
  assert.equal(env.head.children.length, 5);
});

test("offline guard defers installation until the body exists", async () => {
  const env = fakeDocument({ deferBody: true });
  globalThis.document = env.document;
  const { installTDesignIconOfflineGuard } = await import(sourceUrl("deferred"));

  installTDesignIconOfflineGuard();
  assert.equal(env.body.children.length, 0);
  assert.equal(env.head.children.length, 0);

  env.ready();
  assert.equal(env.body.children.length, 5);
  assert.equal(env.head.children.length, 5);
});

test("offline guard is safe outside a browser document", async () => {
  globalThis.document = undefined;
  const { installTDesignIconOfflineGuard } = await import(sourceUrl("no-document"));
  assert.doesNotThrow(() => installTDesignIconOfflineGuard());
});
