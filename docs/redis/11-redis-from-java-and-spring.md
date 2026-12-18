---
level: Senior
summary: Using Redis from Java and Spring Boot 4.2, Lettuce and Jedis compared, the Spring Data Redis 4.2.1 and Boot defaults read from the jars (no cache TTL, null values cached, JDK serialization, a 60-second Lettuce command timeout, pool settings), a caching configuration, @Cacheable with sync, and Lua-backed limiter and lock code compiled against the jars.
objectives:
  - Configure Lettuce or Jedis with sensible timeouts and topology handling
  - Replace Spring's risky Redis cache defaults
  - Call scripts and locks safely from Spring
related: [spring-boot/index.md, redis/03-caching-patterns.md, redis/09-rate-limiting-and-locks.md]
refs: [spring-data-redis, lettuce, boot-caching]
---
# Redis from Java and Spring

## Clients

| | Lettuce (Spring Boot default) | Jedis |
|---|---|---|
| model | Netty, asynchronous and reactive, thread-safe connections | blocking, one connection per thread from a pool |
| connections | one shared connection usually suffices; pool for blocking or transactional commands | pool required |
| cluster and Sentinel | yes, with topology refresh | yes |

Boot 4.2.1 manages **Lettuce 7.8.0** and **Jedis 8.0.2**, with **Spring Data Redis 4.2.1**.

## Defaults, read from the jars

```text title="Observed: Spring Data Redis 4.2.1 and Lettuce 7.8.0 defaults"
RedisCacheConfiguration.defaultCacheConfig()
  ttl              PT0S              (0 = entries never expire)
  cacheNullValues  true
  usePrefix        true, prefix for 'products' = "products::"
  value bytes      AC ED ...         (JDK serialization)
Lettuce RedisURI default timeout     PT1M   (60 seconds)
```

```text title="Observed: Spring Boot 4.2.1 configuration metadata"
spring.cache.redis.time-to-live         (no default: no expiry)
spring.cache.redis.cache-null-values    true
spring.cache.redis.use-key-prefix       true
spring.data.redis.lettuce.pool.*        max-active 8, max-idle 8, min-idle 0, max-wait -1ms (wait forever)
spring.data.redis.lettuce.cluster.refresh.dynamic-refresh-sources   true
spring.data.redis.lettuce.shutdown-timeout                          100ms
```

Three of these cause incidents:

- **No TTL**: cache entries live until evicted, so stale data persists after missed invalidations, and memory fills.
- **JDK serialization**: values are tied to Java class versions (a renamed field breaks reads after a deploy), unreadable from other languages, and larger than JSON.
- **A 60-second command timeout**: when Redis stalls, each request thread waits up to a minute for a cache that should answer in a millisecond, which turns a cache incident into a full outage. Set it to a few hundred milliseconds and treat a timeout as a miss.

## A safer configuration

This compiles against Spring Boot 4.2.1 and Spring Data Redis 4.2.1:

```java
import java.time.Duration;
import org.springframework.boot.cache.autoconfigure.RedisCacheManagerBuilderCustomizer;
import org.springframework.boot.data.redis.autoconfigure.LettuceClientConfigurationBuilderCustomizer;
import org.springframework.cache.annotation.EnableCaching;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.cache.RedisCacheConfiguration;
import org.springframework.data.redis.core.script.RedisScript;
import org.springframework.data.redis.serializer.RedisSerializationContext.SerializationPair;
import org.springframework.data.redis.serializer.RedisSerializer;

@Configuration
@EnableCaching
public class RedisCachingConfig {

    // Defaults replaced: no TTL (entries live forever), nulls cached, JDK serialization.
    @Bean
    RedisCacheConfiguration cacheDefaults() {
        return RedisCacheConfiguration.defaultCacheConfig()
            .entryTtl(Duration.ofMinutes(10))
            .disableCachingNullValues()
            .prefixCacheNameWith("shop:v2:")                       // bump the version to invalidate on format changes
            .serializeValuesWith(SerializationPair.fromSerializer(RedisSerializer.json()));
    }

    // A different TTL per cache.
    @Bean
    RedisCacheManagerBuilderCustomizer perCacheTtl(RedisCacheConfiguration defaults) {
        return builder -> builder
            .withCacheConfiguration("prices", defaults.entryTtl(Duration.ofSeconds(30)))
            .withCacheConfiguration("catalog", defaults.entryTtl(Duration.ofHours(1)));
    }

    // Lettuce's default command timeout is 60 s: far too long for a cache in a request path.
    @Bean
    LettuceClientConfigurationBuilderCustomizer redisTimeouts() {
        return builder -> builder.commandTimeout(Duration.ofMillis(250));
    }

    // Token bucket, atomic in Redis. KEYS[1] = bucket, ARGV = capacity, refill per second, now in ms.
    @Bean
    RedisScript<Long> tokenBucket() {
        return RedisScript.of("""
            local b = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
            local cap, rate, now = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
            local tokens = tonumber(b[1]) or cap
            local ts = tonumber(b[2]) or now
            tokens = math.min(cap, tokens + (now - ts) / 1000 * rate)
            local allowed = 0
            if tokens >= 1 then tokens = tokens - 1; allowed = 1 end
            redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now)
            redis.call('PEXPIRE', KEYS[1], math.ceil(cap / rate * 1000))
            return allowed
            """, Long.class);
    }
}
```

- `RedisSerializer.json()` is a `GenericJacksonJsonRedisSerializer` on Jackson 3. It stores the class name, so values come back as the right type, records included:

```text title="Observed: RedisSerializer.json(), Spring Data Redis 4.2.1"
record: {"@class":"JsonProbe$Product","id":"42","price":990} -> Product
class:  {"@class":"JsonProbe$Box","id":"7"} -> Box
```

The class name in every value still couples the cache to your package layout: renaming or moving a class breaks reads of old entries. The versioned prefix lets a release start a fresh keyspace instead.
- For a cache, **catch Redis exceptions and fall back to the source**. Spring's `CacheErrorHandler` (via `CachingConfigurer`) lets cache errors be logged instead of failing the request.

## Using it

```java
import java.time.Duration;
import java.util.List;
import java.util.UUID;
import org.springframework.cache.annotation.CacheEvict;
import org.springframework.cache.annotation.Cacheable;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.RedisScript;
import org.springframework.stereotype.Service;

@Service
public class ProductService {
    record Product(String id, String name, long pricePaise) {}
    interface ProductRepository { Product findById(String id); void save(Product p); }

    private final ProductRepository repository;
    private final StringRedisTemplate redis;
    private final RedisScript<Long> tokenBucket;
    private static final RedisScript<Long> RELEASE = RedisScript.of(
        "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end", Long.class);

    public ProductService(ProductRepository repository, StringRedisTemplate redis, RedisScript<Long> tokenBucket) {
        this.repository = repository; this.redis = redis; this.tokenBucket = tokenBucket;
    }

    // sync = true: concurrent misses in THIS instance wait for one load (other instances still load once each).
    @Cacheable(cacheNames = "catalog", key = "#id", sync = true)
    public Product find(String id) { return repository.findById(id); }

    // Write to the database first, then delete the cache entry (not update it).
    @CacheEvict(cacheNames = "catalog", key = "#p.id()")
    public void update(Product p) { repository.save(p); }

    public boolean allow(String userId) {
        Long ok = redis.execute(tokenBucket, List.of("rl:" + userId), "20", "10", String.valueOf(System.currentTimeMillis()));
        return ok != null && ok == 1L;
    }

    public void withLock(String orderId, Runnable work) {
        String key = "lock:order:" + orderId, token = UUID.randomUUID().toString();
        Boolean acquired = redis.opsForValue().setIfAbsent(key, token, Duration.ofSeconds(30));   // SET NX PX
        if (!Boolean.TRUE.equals(acquired)) throw new IllegalStateException("busy");
        try { work.run(); }
        finally { redis.execute(RELEASE, List.of(key), token); }   // delete only if we still own it
    }
}
```

- `@Cacheable(sync = true)` makes concurrent misses for the same key **within one instance** wait for a single load. Across instances each still loads once, so for very hot keys combine with a rebuild lock or early refresh ([caching patterns](03-caching-patterns.md)).
- `@CacheEvict` after the repository write matches "database first, then delete". Inside a transaction, evict after commit (`@TransactionalEventListener` or a transaction-aware cache manager) so a rollback does not leave the cache empty for no reason, or worse, a concurrent read caches an uncommitted value.
- `setIfAbsent(key, value, ttl)` is `SET NX PX`; the release script is the compare-and-delete from [lesson 9](09-rate-limiting-and-locks.md).

## Engineering scenario

A Redis primary failed over at peak. Clients had the default 60-second command timeout and no fallback; Tomcat's 200 threads all blocked on cache calls within seconds, and the whole API returned 503 for the 20 seconds of failover even for requests that did not need the cache. With a 250 ms command timeout, a `CacheErrorHandler` that logs and continues, and a bulkhead around cache calls, the next failover cost slightly higher database load and no errors.

## Common mistakes

- Leaving the default TTL (none) and JDK serialization.
- The 60-second default command timeout in a request path.
- Treating cache errors as request errors.
- `KEYS` through `RedisTemplate.keys(...)` in production code.
- A new connection per request with Jedis and no pool.

## Interview questions

??? question "What would you change in Spring's default Redis cache setup?"
    Set a TTL (the default is none), switch from JDK serialization to JSON or another stable format, decide on caching nulls deliberately, version the key prefix, set a short command timeout, and add a cache error handler so Redis failures degrade to cache misses.

??? question "Lettuce or Jedis?"
    Lettuce, the Boot default, multiplexes many threads over one thread-safe connection and supports async and reactive use with cluster topology refresh. Jedis is a simple blocking client that needs a pool sized to concurrency. Both work; choose by programming model.

## Exercises

1. Write a `CachingConfigurer` with a `CacheErrorHandler` that logs and swallows get and put errors but rethrows evict errors. Why treat evict differently?
2. Configure Lettuce for a three-node cluster with periodic topology refresh every 30 seconds.

## Summary

Spring Data Redis defaults to no TTL, cached nulls and JDK serialization, and Lettuce to a 60-second timeout. Replace them: TTLs per cache, JSON values, versioned prefixes, short timeouts and graceful fallback. Use `sync = true`, evict after writes, and scripts for atomic limits and lock release.
