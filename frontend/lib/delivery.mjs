export function deliveryError(stop, result, reason, quantity, kg) {
  if (result !== "Thành công" && !reason.trim()) return "Nhập lý do khi không hoàn thành toàn bộ.";
  if (result !== "Một phần") return null;
  if (stop.stop_type === "Lấy hàng") {
    if (!(+kg > 0 && +kg < +stop.weight_kg) || +Number(kg).toFixed(2) !== +kg) {
      return "Khối lượng thực lấy phải lớn hơn 0, nhỏ hơn khối lượng đơn và có tối đa 2 chữ số thập phân.";
    }
    return null;
  }
  if (!Number.isInteger(+quantity) || !(+quantity > 0 && +quantity < +stop.remaining_quantity)) {
    return "Số kiện thực giao phải là số nguyên dương nhỏ hơn số kiện còn lại.";
  }
  if (!(+kg > 0 && +kg < +stop.remaining_weight_kg) || +Number(kg).toFixed(2) !== +kg) {
    return "Khối lượng thực giao phải lớn hơn 0, nhỏ hơn khối lượng còn lại và có tối đa 2 chữ số thập phân.";
  }
  return null;
}

export function tripActions(trip) {
  const waiting = trip.status === "Chờ khởi hành";
  const paused = trip.status === "Tạm dừng";
  const incident = trip.status === "Có sự cố";
  const running = trip.status === "Đang vận chuyển";
  const started = !!trip.actual_start || !!trip.actual_end || trip.history.some(h => h.new_status === "Đang vận chuyển");
  const unresolved = trip.incidents.some(i => i.status !== "Đã xử lý");
  return {
    cancel: !started && (waiting || paused || incident),
    report: waiting || running,
    pause: running || incident,
    start: !started && !unresolved && (waiting || paused || incident),
    resume: !!trip.actual_start && !trip.actual_end && !unresolved && paused,
    finish: !!trip.actual_start && !trip.actual_end && (running || incident),
  };
}
