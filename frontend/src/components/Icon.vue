<script setup lang="ts">
import browse from "../assets/icon-browse.svg";
import ontology from "../assets/icon-ontology.svg";
import term from "../assets/icon-term.svg";
import metric from "../assets/icon-metric.svg";
import rule from "../assets/icon-rule.svg";
import process from "../assets/icon-process.svg";
import policy from "../assets/icon-policy.svg";
import experience from "../assets/icon-experience.svg";
import analysis from "../assets/icon-analysis.svg";
import reasoning from "../assets/icon-reasoning.svg";
import decision from "../assets/icon-decision.svg";
import action from "../assets/icon-action.svg";
import data from "../assets/icon-data.svg";
import mapping from "../assets/icon-mapping.svg";
import dev from "../assets/icon-dev.svg";
import assets from "../assets/icon-assets.svg";

const icons: Record<string, string> = {
  browse, ontology, term, metric, rule, process, policy, experience, analysis, reasoning, decision, action, data, mapping, dev, assets,
};
defineProps<{ name: string }>();
</script>

<template>
  <img :src="icons[name] || icons.browse" alt="" />
</template>
