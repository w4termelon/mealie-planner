import { mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it } from "vitest";
import SmartPlannerMemberEditor from "./SmartPlannerMemberEditor.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

// Vuetify is not installed in unit tests: minimal stand-ins for the controls under test
const inputs = {
  VCombobox: {
    props: ["modelValue", "items"],
    emits: ["update:modelValue"],
    template: `<div><input :value="typeof modelValue === 'string' ? modelValue : modelValue?.title" @input="$emit('update:modelValue', $event.target.value)" />
      <button v-for="item in items" :key="item.value" :data-test="'pick-' + item.value" @click="$emit('update:modelValue', item)">{{ item.title }}</button></div>`,
  },
  VBtn: { emits: ["click"], template: `<button class="action" @click="$emit('click')"><slot /></button>` },
};

const users = [{ id: "u1", name: "Mert" }];

function mountEditor(member: object | null) {
  return mount(SmartPlannerMemberEditor, {
    props: { member: member as never, users, groups: [] },
    global: { components: inputs },
  });
}

function saved(w: ReturnType<typeof mountEditor>) {
  return w.emitted("save")?.[0]?.[0];
}

const saveButton = (w: ReturnType<typeof mountEditor>) => w.findAll("button.action")[0]!;

describe("SmartPlannerMemberEditor", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("links a picked household account and takes its name", async () => {
    const w = mountEditor(null);
    await w.find("[data-test=pick-u1]").trigger("click");
    await saveButton(w).trigger("click");
    expect(saved(w)).toMatchObject({ name: "Mert", userId: "u1" });
  });

  it("saves typed text as a guest without an account", async () => {
    const w = mountEditor(null);
    await w.find("[data-test=member-name] input").setValue(" Kim ");
    await saveButton(w).trigger("click");
    expect(saved(w)).toMatchObject({ name: "Kim", userId: null });
  });

  it("keeps a linked member linked and offers no delete", async () => {
    const member = { id: "m1", name: "Mert", userId: "u1", portionFactor: 1, active: true, preferences: [] };
    const w = mountEditor(member);
    expect(w.find("[data-test=member-name]").exists()).toBe(false);
    expect(w.findAll("button.action")).toHaveLength(1);
    await saveButton(w).trigger("click");
    expect(saved(w)).toMatchObject({ name: "Mert", userId: "u1" });
  });

  it("lets a guest be deleted", () => {
    const member = { id: "m2", name: "Kim", userId: null, portionFactor: 1, active: true, preferences: [] };
    const w = mountEditor(member);
    expect(w.find("[data-test=member-name]").exists()).toBe(true);
    expect(w.findAll("button.action")).toHaveLength(2);
  });
});
