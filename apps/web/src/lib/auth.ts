import {
  AuthenticationDetails,
  CognitoUser,
  CognitoUserAttribute,
  CognitoUserPool,
  type ICognitoStorage,
} from "amazon-cognito-identity-js";
import { env } from "./env";

const sessionStorageAdapter: ICognitoStorage = {
  setItem(key: string, value: string): void {
    sessionStorage.setItem(key, value);
  },
  getItem(key: string): string | null {
    return sessionStorage.getItem(key);
  },
  removeItem(key: string): void {
    sessionStorage.removeItem(key);
  },
  clear(): void {
    const prefix = "CognitoIdentityServiceProvider.";
    const keys: string[] = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const key = sessionStorage.key(i);
      if (key?.startsWith(prefix)) {
        keys.push(key);
      }
    }
    for (const key of keys) {
      sessionStorage.removeItem(key);
    }
  },
};

let userPool: CognitoUserPool | null = null;

function getUserPool(): CognitoUserPool {
  if (!userPool) {
    userPool = new CognitoUserPool({
      UserPoolId: env.NEXT_PUBLIC_COGNITO_USER_POOL_ID,
      ClientId: env.NEXT_PUBLIC_COGNITO_CLIENT_ID,
      Storage: sessionStorageAdapter,
    });
  }
  return userPool;
}

function createCognitoUser(email: string): CognitoUser {
  return new CognitoUser({
    Username: email,
    Pool: getUserPool(),
    Storage: sessionStorageAdapter,
  });
}

export function clearSession(): void {
  const user = getUserPool().getCurrentUser();
  if (user) {
    user.signOut();
  }
  sessionStorageAdapter.clear();
}

export function getCurrentUserEmail(): string | null {
  const user = getUserPool().getCurrentUser();
  if (!user) {
    return null;
  }
  return user.getUsername();
}

export async function isAuthenticated(): Promise<boolean> {
  const token = await getAccessToken();
  return token !== null;
}

export async function getAccessToken(): Promise<string | null> {
  const user = getUserPool().getCurrentUser();
  if (!user) {
    return null;
  }

  return new Promise((resolve) => {
    user.getSession(
      (
        err: Error | null,
        session: {
          isValid: () => boolean;
          getAccessToken: () => { getJwtToken: () => string };
        } | null,
      ) => {
        if (err || !session?.isValid()) {
          resolve(null);
          return;
        }
        resolve(session.getAccessToken().getJwtToken());
      },
    );
  });
}

export async function signIn(email: string, password: string): Promise<void> {
  const user = createCognitoUser(email);
  const authDetails = new AuthenticationDetails({
    Username: email,
    Password: password,
  });

  await new Promise<void>((resolve, reject) => {
    user.authenticateUser(authDetails, {
      onSuccess: () => resolve(),
      onFailure: (error) => reject(error),
      newPasswordRequired: () => {
        reject(new Error("A new password is required. Complete setup in Cognito first."));
      },
    });
  });
}

export async function signUp(email: string, password: string): Promise<void> {
  const attributes = [new CognitoUserAttribute({ Name: "email", Value: email })];

  await new Promise<void>((resolve, reject) => {
    getUserPool().signUp(email, password, attributes, [], (error) => {
      if (error) {
        reject(error);
        return;
      }
      resolve();
    });
  });
}

export async function confirmSignUp(email: string, code: string): Promise<void> {
  const user = createCognitoUser(email);

  await new Promise<void>((resolve, reject) => {
    user.confirmRegistration(code, true, (error) => {
      if (error) {
        reject(error);
        return;
      }
      resolve();
    });
  });
}

export function signOut(): void {
  clearSession();
}
