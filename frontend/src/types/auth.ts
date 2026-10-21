export interface User {
  id: string;
  name: string;
  email: string;
  preferredLanguage: string;
  photoURL?: string;
  phone?: string;
  role?: string;
  bio?: string;
  joinedDate?: string;
}

export interface LoginRequest {
  email: string;
  password?: string;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password?: string;
  preferredLanguage: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}
