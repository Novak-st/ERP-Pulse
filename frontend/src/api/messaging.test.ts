import { describe, expect, it, vi } from "vitest"

import { http } from "./http"
import {
  createDirectRoom,
  createGroupRoom,
  createObjectRoom,
  createRoomMessage,
  getObjectRoom,
  addRoomParticipant,
  listRoomMessages,
  listRoomsPage,
  markRoomRead,
} from "./messaging"

describe("messaging API", () => {
  it("requests rooms with list params", async () => {
    const response = { count: 1, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listRoomsPage({
      page: 2,
      pageSize: 25,
      search: "supply",
      ordering: "-updated_at",
    })

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/messaging/rooms/", {
      params: {
        page: 2,
        page_size: 25,
        search: "supply",
        ordering: "-updated_at",
      },
    })
  })

  it("creates direct, group, and object rooms", async () => {
    const directRoom = { id: 1, room_type: "direct" }
    const groupRoom = { id: 2, room_type: "group" }
    const objectRoom = { id: 3, room_type: "object" }
    const postSpy = vi.spyOn(http, "post")
    postSpy.mockResolvedValueOnce({ data: directRoom })
    postSpy.mockResolvedValueOnce({ data: groupRoom })
    postSpy.mockResolvedValueOnce({ data: objectRoom })

    await createDirectRoom(7)
    await createGroupRoom({ title: "Supply", participants: [7, 8] })
    await createObjectRoom("purchase_request", 12)

    expect(postSpy).toHaveBeenNthCalledWith(1, "/messaging/rooms/direct/", { user: 7 })
    expect(postSpy).toHaveBeenNthCalledWith(2, "/messaging/rooms/group/", {
      title: "Supply",
      participants: [7, 8],
    })
    expect(postSpy).toHaveBeenNthCalledWith(3, "/messaging/object-room/", {
      target_type: "purchase_request",
      target_id: 12,
    })
  })

  it("creates a group room without an explicit participants list", async () => {
    const response = { id: 5, room_type: "group" }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await createGroupRoom({ title: "Solo group" })

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/messaging/rooms/group/", {
      title: "Solo group",
    })
  })

  it("looks up an object room without creating it", async () => {
    const response = { id: 3, room_type: "object" }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await getObjectRoom("production_task", 22)

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/messaging/object-room/", {
      params: {
        target_type: "production_task",
        target_id: 22,
      },
    })
  })

  it("creates a repair request object room", async () => {
    const response = { id: 8, room_type: "object" }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await createObjectRoom("repair_request", 44)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/messaging/object-room/", {
      target_type: "repair_request",
      target_id: 44,
    })
  })

  it("lists room messages on the paginated contract", async () => {
    const response = {
      count: 1,
      next: null,
      previous: null,
      results: [{ id: 9, room: 4, body: "Please check" }],
    }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listRoomMessages(4, { page: 3, pageSize: 50 })

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/messaging/rooms/4/messages/", {
      params: {
        page: 3,
        page_size: 50,
      },
    })
  })

  it("marks a room read", async () => {
    const response = { id: 4, unread_count: 0 }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await markRoomRead(4)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/messaging/rooms/4/read/")
  })

  it("adds a participant to a room", async () => {
    const response = { id: 4, participants: [{ user: 12 }] }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await addRoomParticipant(4, 12)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/messaging/rooms/4/participants/", { user: 12 })
  })

  it("creates a multipart room message with body and files", async () => {
    const response = { id: 11, room: 4, body: "Attached" }
    const file = new File(["hello"], "note.txt", { type: "text/plain" })
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await createRoomMessage(4, "Attached", [file])

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledTimes(1)
    const [url, formData, config] = postSpy.mock.calls[0]
    expect(url).toBe("/messaging/rooms/4/messages/")
    expect(formData).toBeInstanceOf(FormData)
    expect((formData as FormData).get("body")).toBe("Attached")
    expect((formData as FormData).getAll("files")).toEqual([file])
    expect(config).toEqual({ headers: { "Content-Type": "multipart/form-data" } })
  })
})
