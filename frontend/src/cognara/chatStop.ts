export const STOP_RECEIVING_NOTICE =
  "远端执行状态未知，可能仍在运行。请刷新记录核对结果，不要立即重复可能产生副作用的请求。";

export const STOP_RECEIVING_ANNOUNCEMENT =
  "已停止接收回答；停止接收不代表远端已经取消";

export function remoteCancelNotice(
  status: unknown,
  recoveryRequired = false,
): string {
  const recovery = recoveryRequired
    ? " 后端保留了恢复凭据，请刷新记录核对，不要立即重复有副作用的请求。"
    : " 请刷新记录核对最终状态。";
  switch (status) {
    case "ACCEPTED":
      return "远端已受理取消请求，但受理不等于已经停止。" + recovery;
    case "CANCELED":
      return "远端报告执行已取消。" + recovery;
    case "ALREADY_TERMINAL":
      return "远端执行已经结束，本次取消没有重新执行业务。" + recovery;
    case "NOT_SUPPORTED":
      return "当前同步执行没有可用的远端取消能力；已停止本地接收，但不能声称远端已经取消。" + recovery;
    case "UNREACHABLE":
      return "无法连接远端确认取消状态。" + recovery;
    default:
      return recoveryRequired
        ? "远端执行状态未知，可能仍在运行。" + recovery
        : STOP_RECEIVING_NOTICE;
  }
}
