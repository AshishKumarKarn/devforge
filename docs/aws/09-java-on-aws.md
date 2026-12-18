---
level: Senior
summary: Writing Java services against AWS with the AWS SDK for Java v2, compiled against SDK 2.61.3, long-lived thread-safe clients, credentials from the default provider chain and workload roles, explicit timeouts and retries, DynamoDB conditional writes, an SQS long-polling consumer, S3 presigning, and Spring Cloud AWS.
objectives:
  - Configure SDK v2 clients for production
  - Get credentials without keys in any environment
  - Use DynamoDB, SQS and S3 from Java correctly
related: [aws/02-iam-and-policy-evaluation.md, aws/06-databases-aurora-and-dynamodb.md, aws/07-messaging-sqs-sns-and-eventbridge.md]
refs: [aws-sdk-java, aws-credentials-chain, aws-retries]
---
# Java on AWS

## One class, three services

This compiles against AWS SDK for Java **2.61.3**. It shows the production habits: one client per service built once and shared, explicit per-attempt and total timeouts, standard retries, and no credentials in code.

```java
import java.time.Duration;
import java.util.List;
import java.util.Map;
import software.amazon.awssdk.core.client.config.ClientOverrideConfiguration;
import software.amazon.awssdk.core.retry.RetryMode;
import software.amazon.awssdk.http.urlconnection.UrlConnectionHttpClient;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.dynamodb.DynamoDbClient;
import software.amazon.awssdk.services.dynamodb.model.AttributeValue;
import software.amazon.awssdk.services.dynamodb.model.ConditionalCheckFailedException;
import software.amazon.awssdk.services.dynamodb.model.PutItemRequest;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.Message;
import software.amazon.awssdk.services.sqs.model.ReceiveMessageRequest;

/** AWS SDK for Java v2: one long-lived client per service, explicit timeouts and retries, credentials from the default chain. */
public class OrdersAws {
    // Clients are thread-safe and expensive to build: create once, share, close on shutdown.
    static final ClientOverrideConfiguration CONFIG = ClientOverrideConfiguration.builder()
        .apiCallAttemptTimeout(Duration.ofSeconds(2))      // one HTTP attempt
        .apiCallTimeout(Duration.ofSeconds(6))             // all attempts including retries and backoff
        .retryStrategy(RetryMode.STANDARD)                 // 3 attempts, exponential backoff with jitter
        .build();

    final DynamoDbClient dynamo = DynamoDbClient.builder()
        .region(Region.EU_WEST_1)                           // credentials: env, profile, web identity (EKS), container or instance role
        .httpClientBuilder(UrlConnectionHttpClient.builder())
        .overrideConfiguration(CONFIG)
        .build();
    final SqsClient sqs = SqsClient.builder().region(Region.EU_WEST_1).overrideConfiguration(CONFIG).build();
    final S3Presigner presigner = S3Presigner.builder().region(Region.EU_WEST_1).build();

    /** Optimistic locking: the write succeeds only if nobody changed the item since we read version n. */
    boolean updateStatus(String orderId, String status, long expectedVersion) {
        try {
            dynamo.putItem(PutItemRequest.builder()
                .tableName("orders")
                .item(Map.of(
                    "pk", AttributeValue.fromS("ORDER#" + orderId),
                    "status", AttributeValue.fromS(status),
                    "version", AttributeValue.fromN(Long.toString(expectedVersion + 1))))
                .conditionExpression("version = :v")
                .expressionAttributeValues(Map.of(":v", AttributeValue.fromN(Long.toString(expectedVersion))))
                .build());
            return true;
        } catch (ConditionalCheckFailedException e) {
            return false;                                   // someone else won: re-read and retry, or report a conflict
        }
    }

    /** Long polling consumer: delete only after processing, so a crash makes the message visible again. */
    void consume(String queueUrl) {
        List<Message> batch = sqs.receiveMessage(ReceiveMessageRequest.builder()
            .queueUrl(queueUrl)
            .maxNumberOfMessages(10)
            .waitTimeSeconds(20)                            // long polling: fewer empty, billed receives
            .visibilityTimeout(60)                          // longer than the worst processing time
            .build()).messages();
        for (Message m : batch) {
            process(m.body());                              // must be idempotent: delivery is at least once
            sqs.deleteMessage(b -> b.queueUrl(queueUrl).receiptHandle(m.receiptHandle()));
        }
    }

    /** Let the browser download straight from S3 for 10 minutes, without the bytes passing through the service. */
    String downloadLink(String key) {
        return presigner.presignGetObject(GetObjectPresignRequest.builder()
            .signatureDuration(Duration.ofMinutes(10))
            .getObjectRequest(GetObjectRequest.builder().bucket("shop-invoices").key(key).build())
            .build()).url().toString();
    }

    void process(String body) { }
}
```

- **Clients are thread-safe and heavy** (HTTP connection pools, credential caches). Create one per service per application, as Spring beans, and close them on shutdown. A new client per request leaks connections and slows every call.
- **Timeouts**: `apiCallAttemptTimeout` bounds one HTTP attempt; `apiCallTimeout` bounds the whole call including retries. Without them, a call can hang far longer than your caller's own timeout.
- **HTTP client**: the Apache client is the default for sync clients; the URL connection client starts faster and is smaller (good for Lambda); the CRT and Netty clients serve async clients.
- **Region** explicitly, or from the environment (`AWS_REGION`) on Lambda and ECS.

## Where credentials come from

```mermaid
flowchart TD
    %% narration: The default credentials provider chain tries sources in order: Java system properties, environment variables,
    %% narration: web identity tokens used by EKS and CI, the shared profile files, the container credentials endpoint used by ECS
    %% narration: and EKS Pod Identity, and finally the EC2 instance metadata service. The first source that has credentials wins.
    A["system properties"] --> B["environment variables AWS_ACCESS_KEY_ID ..."]
    B --> C["web identity token file: IRSA on EKS, OIDC in CI"]
    C --> D["~/.aws/credentials and config profiles, SSO"]
    D --> E["container credentials endpoint: ECS task role, EKS Pod Identity"]
    E --> F["EC2 instance metadata: instance profile"]
```

The same code runs everywhere: on a laptop it uses your SSO profile, on ECS the task role, on EKS Pod Identity, on Lambda the execution role. Temporary credentials are refreshed in the background. If the chain picks the wrong source (a stale environment variable on a laptop), the error is usually `AccessDenied` for an unexpected principal: check with `aws sts get-caller-identity`.

## How a call flows

```mermaid
sequenceDiagram
    %% narration: The SDK resolves credentials from the chain and caches them, signs the request with SigV4, and sends it with the
    %% narration: attempt timeout. On a throttling or 5xx error it waits with jittered backoff and retries, up to three attempts,
    %% narration: all within the total call timeout. A conditional check failure is not retried and is returned as an exception.
    participant A as orders code
    participant S as SDK client
    participant C as credentials provider
    participant D as DynamoDB
    A->>S: putItem with condition
    S->>C: resolve credentials, cached until near expiry
    C-->>S: temporary role credentials
    S->>S: SigV4 sign
    S->>D: attempt 1, 2 s attempt timeout
    D-->>S: 400 ThrottlingException
    S->>S: backoff with jitter
    S->>D: attempt 2
    D-->>S: 400 ConditionalCheckFailedException
    S-->>A: throw, not retryable
```

## Spring Cloud AWS

Spring Cloud AWS 3.x builds on SDK v2: auto-configured clients, `@SqsListener` consumers with acknowledgement and visibility handling, `S3Template`, Parameter Store and Secrets Manager as property sources, and DynamoDB templates. It is a good default in Spring Boot services; the habits above (timeouts, idempotency, one client per service) still apply.

## Local development and tests

Use Testcontainers with **LocalStack** to run S3, SQS and DynamoDB in integration tests, or DynamoDB Local. Point clients at it with `endpointOverride`. Test the failure paths too: throttling, conditional check failures and duplicate messages.

## Interview angle

??? question "What are the common mistakes with the AWS SDK in Java services?"
    Creating a client per request instead of sharing one; no timeouts, so calls hang beyond the caller's deadline; retrying on top of the SDK's own retries; hard-coded access keys instead of the default chain and a workload role; and non-idempotent handling of SQS messages.

??? question "How does an application on EKS get AWS credentials?"
    Through EKS Pod Identity (or IRSA): the pod's service account is associated with an IAM role, and the SDK's default chain obtains temporary credentials for that role from the container credentials endpoint (or a web identity token). No keys are stored in the cluster.
