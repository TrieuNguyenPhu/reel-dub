import "@testing-library/jest-dom/vitest";

process.env.NEXT_PUBLIC_API_BASE_URL = "https://api.example.com";
process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID = "us-east-1_testpool";
process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID = "testclientid";
process.env.NEXT_PUBLIC_COGNITO_REGION = "us-east-1";
