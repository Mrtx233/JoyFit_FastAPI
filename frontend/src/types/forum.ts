export interface ForumPostSummary {
  postId: number
  userId: number
  authorNickname: string
  title: string
  excerpt: string
  likeCount: number
  commentCount: number
  createdAt: string
  status: 1
}

export interface ForumPost extends Omit<ForumPostSummary, 'excerpt'> {
  content: string
}

export interface ForumComment {
  commentId: number
  postId: number
  userId: number
  authorNickname: string
  parentId: number | null
  content: string
  createdAt: string
  status: 1
}

export interface ForumLike {
  likeId: number
  postId: number
  userId: number
  authorNickname: string
  createdAt: string
}

export interface ForumLikeStatus {
  postId: number
  liked: boolean
}

export interface ForumLikeState extends ForumLikeStatus {
  likeCount: number
}

export interface ForumPageQuery {
  page: number
  size: number
  signal?: AbortSignal
}
