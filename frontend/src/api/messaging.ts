import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { PaginatedResponse } from "./production"

export type ChatRoomType = "direct" | "group" | "object"
export type ChatTargetType =
  | "purchase_request"
  | "production_order"
  | "production_task"
  | "logistics_task"
  | "repair_request"

export interface ChatAttachment {
  id: number
  uploaded_by: number
  original_name: string
  mime_type: string
  size: number
  file_url: string
  created_at: string
}

export interface ChatParticipant {
  id: number
  user: number
  username: string
  full_name: string
  role: "owner" | "member"
  last_read_at: string | null
}

export interface ChatMessage {
  id: number
  room: number
  author: number
  author_username: string
  author_full_name: string
  body: string
  attachments: ChatAttachment[]
  created_at: string
  updated_at: string
}

export type ChatLastMessage = ChatMessage | null

export interface ChatRoomTarget {
  type: string
  id: number
  label: string
}

export interface ChatRoom {
  id: number
  room_type: ChatRoomType
  title: string
  display_title: string
  participants: ChatParticipant[]
  unread_count: number
  last_message: ChatLastMessage
  target: ChatRoomTarget | null
  created_at: string
  updated_at: string
}

export interface GroupRoomPayload {
  title: string
  participants?: number[]
}

export async function listRoomsPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<ChatRoom>>("/messaging/rooms/", {
    params: buildListParams(params),
  })
  return data
}

export async function createDirectRoom(user: number) {
  const { data } = await http.post<ChatRoom>("/messaging/rooms/direct/", { user })
  return data
}

export async function createGroupRoom(payload: GroupRoomPayload) {
  const { data } = await http.post<ChatRoom>("/messaging/rooms/group/", payload)
  return data
}

export async function createObjectRoom(targetType: ChatTargetType, targetId: number) {
  const { data } = await http.post<ChatRoom>("/messaging/object-room/", {
    target_type: targetType,
    target_id: targetId,
  })
  return data
}

export async function getObjectRoom(targetType: ChatTargetType, targetId: number) {
  const { data } = await http.get<ChatRoom>("/messaging/object-room/", {
    params: {
      target_type: targetType,
      target_id: targetId,
    },
  })
  return data
}

export async function listRoomMessages(roomId: number, params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<ChatMessage>>(`/messaging/rooms/${roomId}/messages/`, {
    params: buildListParams(params),
  })
  return data
}

export async function createRoomMessage(roomId: number, body: string, files: File[] = []) {
  const formData = new FormData()
  formData.append("body", body)
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<ChatMessage>(`/messaging/rooms/${roomId}/messages/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function markRoomRead(roomId: number) {
  const { data } = await http.post<ChatRoom>(`/messaging/rooms/${roomId}/read/`)
  return data
}

export async function addRoomParticipant(roomId: number, user: number) {
  const { data } = await http.post<ChatRoom>(`/messaging/rooms/${roomId}/participants/`, { user })
  return data
}
