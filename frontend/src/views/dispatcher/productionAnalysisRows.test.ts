import { describe, expect, it } from "vitest"

import { groupAnalysisRequirementRows } from "./productionAnalysisRows"
import type { AvailabilityReport } from "@/api/production"

const report: AvailabilityReport = {
  missing_specifications: [],
  missing_routing: [],
  lines: [
    {
      line_id: 101,
      planned_quantity: "1.000",
      finished_good_on_hand_quantity: "0.000",
      finished_good_reserved_quantity: "0.000",
      finished_good_available_quantity: "0.000",
      finished_good_shortage_quantity: "1.000",
      required: [
        {
          item_id: 501,
          item_sku: "MAT-501",
          item_name: "Shared material",
          item_type: "material",
          supply_warehouse_id: 7,
          supply_warehouse_code: "OSN",
          supply_balance_id: 70,
          is_manufacturable: false,
          active_specification_id: null,
          needed_quantity: "2.000",
          on_hand_quantity: "5.000",
          available_quantity: "5.000",
          reserved_for_order_quantity: "1.000",
          remaining_shortage_quantity: "1.000",
          shortage_quantity: "1.000",
          production_shortage_quantity: "0.000",
          suggested_production_quantity: "0.000",
          supply_status: "partially_reserved",
        },
      ],
    },
    {
      line_id: 102,
      planned_quantity: "1.000",
      finished_good_on_hand_quantity: "0.000",
      finished_good_reserved_quantity: "0.000",
      finished_good_available_quantity: "0.000",
      finished_good_shortage_quantity: "1.000",
      required: [
        {
          item_id: 501,
          item_sku: "MAT-501",
          item_name: "Shared material",
          item_type: "material",
          supply_warehouse_id: 7,
          supply_warehouse_code: "OSN",
          supply_balance_id: 70,
          is_manufacturable: false,
          active_specification_id: null,
          needed_quantity: "3.000",
          on_hand_quantity: "5.000",
          available_quantity: "5.000",
          reserved_for_order_quantity: "2.000",
          remaining_shortage_quantity: "1.000",
          shortage_quantity: "1.000",
          production_shortage_quantity: "0.000",
          suggested_production_quantity: "0.000",
          supply_status: "partially_reserved",
        },
      ],
    },
  ],
}

describe("groupAnalysisRequirementRows", () => {
  it("groups the same component from multiple order lines into one row", () => {
    const rows = groupAnalysisRequirementRows(report, [
      { id: 101, line_no: 10 },
      { id: 102, line_no: 20 },
    ])

    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({
      line_id: 101,
      line_ids: [101, 102],
      line_no: "10/20",
      item_id: 501,
      needed_quantity: "5.000",
      on_hand_quantity: "5.000",
      available_quantity: "5.000",
      reserved_for_order_quantity: "3.000",
      remaining_shortage_quantity: "2.000",
      shortage_quantity: "2.000",
      production_shortage_quantity: "0.000",
    })
  })
})
