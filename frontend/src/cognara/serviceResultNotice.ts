import type { ServiceResult } from "./types";

export interface ServiceResultNotice {
  tone: "info" | "warning" | "error";
  message: string;
}

export function serviceResultNotice(
  result: ServiceResult | null | undefined,
): ServiceResultNotice | null {
  if (result?.status === "EMPTY") {
    return {
      tone: "info",
      message: "本次查询未返回满足条件的数据。EMPTY 表示无数据，不等同于数值 0。",
    };
  }
  if (result?.status === "PARTIAL") {
    return {
      tone: "warning",
      message:
        "本次结果不完整：" +
        (result.partial_reason || "提供方未返回完整结果"),
    };
  }
  if (result?.status === "FAILED") {
    return {
      tone: "error",
      message: "业务执行失败，当前消息不包含可用结果。",
    };
  }
  return null;
}
