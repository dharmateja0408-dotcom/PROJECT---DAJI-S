import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  api,
  setAccessToken,
  type User,
  type Business,
  type TokenResponse,
} from "../lib/api";

interface AuthContextType {
  user: User | null;
  businesses: Business[];
  activeBusiness: Business | null;
  isAuthenticated: boolean;
  isLoading: boolean;

  signIn: (credentials: {
    email: string;
    password: string;
  }) => Promise<number>;

  register: (data: {
    email: string;
    full_name: string;
    password: string;
  }) => Promise<void>;

  createBusiness: (data: {
    name: string;
    business_type: string;
    timezone: string;
  }) => Promise<void>;

  selectBusiness: (business: Business) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

interface RestoredSession {
  token: string;
  user: User;
  businesses: Business[];
}

// Share one startup refresh request across React Strict Mode remounts.
let initialSessionPromise: Promise<RestoredSession | null> | null = null;

function restoreInitialSession(): Promise<RestoredSession | null> {
  if (!initialSessionPromise) {
    initialSessionPromise = (async () => {
      try {
        const tokenResponse = await api.post<TokenResponse>("/auth/refresh");
        const token = tokenResponse.data.access_token;

        setAccessToken(token);

        const [userResponse, businessResponse] = await Promise.all([
          api.get<User>("/auth/me"),
          api.get<Business[]>("/businesses/"),
        ]);

        return {
          token,
          user: userResponse.data,
          businesses: businessResponse.data,
        };
      } catch {
        setAccessToken(null);
        return null;
      }
    })();
  }

  return initialSessionPromise;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [activeBusiness, setActiveBusiness] = useState<Business | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;

    restoreInitialSession()
      .then((session) => {
        if (!active || !session) {
          return;
        }

        setToken(session.token);
        setUser(session.user);
        setBusinesses(session.businesses);

        setActiveBusiness(
          session.businesses.length === 1
            ? session.businesses[0]
            : null
        );
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  async function signIn(credentials: {
    email: string;
    password: string;
  }): Promise<number> {
    try {
      const response = await api.post<TokenResponse>(
        "/auth/login",
        credentials
      );

      const accessToken = response.data.access_token;

      setAccessToken(accessToken);
      setToken(accessToken);

      const [userResponse, businessResponse] = await Promise.all([
        api.get<User>("/auth/me"),
        api.get<Business[]>("/businesses/"),
      ]);

      const businessList = businessResponse.data;

      setUser(userResponse.data);
      setBusinesses(businessList);

      setActiveBusiness(
        businessList.length === 1 ? businessList[0] : null
      );

      return businessList.length;
    } catch (error) {
      setAccessToken(null);
      setToken(null);
      setUser(null);
      setBusinesses([]);
      setActiveBusiness(null);

      // Invalidate a failed login-session attempt when possible.
      try {
        await api.post("/auth/logout");
      } catch {
        // Local authentication state is still cleared below.
      }

      throw error;
    }
  }

  async function register(data: {
    email: string;
    full_name: string;
    password: string;
  }): Promise<void> {
    await api.post("/auth/register", data);

    await signIn({
      email: data.email,
      password: data.password,
    });
  }

  async function createBusiness(data: {
    name: string;
    business_type: string;
    timezone: string;
  }): Promise<void> {
    const response = await api.post<Business>("/businesses/", data);

    const business = response.data;

    setBusinesses((previous) => [...previous, business]);
    setActiveBusiness(business);
  }

  function selectBusiness(business: Business) {
    setActiveBusiness(business);
  }

  async function signOut(): Promise<void> {
    try {
      await api.post("/auth/logout");
    } finally {
      setAccessToken(null);
      setToken(null);
      setUser(null);
      setBusinesses([]);
      setActiveBusiness(null);
    }
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        businesses,
        activeBusiness,
        isAuthenticated: Boolean(token && user),
        isLoading,
        signIn,
        register,
        createBusiness,
        selectBusiness,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }

  return context;
}
