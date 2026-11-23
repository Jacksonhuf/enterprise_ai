package applications

// CountPendingOutbox returns PENDING rows across tenants (operations probe).
func CountPendingOutbox(st State) int {
	n := 0
	for _, row := range st.Outbox {
		if row.Status == "PENDING" {
			n++
		}
	}
	return n
}